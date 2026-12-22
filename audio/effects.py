from dataclasses import dataclass

import numpy as np
from scipy.signal import sosfilt

from utils.config import get_config

from .convolution import StreamingConvolver


def _biquad_sos(
    f0: float, Q: float, fs: int, db_gain: float = 0.0, ftype: str = "peaking"
):
    f0 = min(f0, (fs / 2.0) * (1.0 - np.finfo(np.float32).eps))
    A = 10 ** (db_gain / 40.0)
    w0 = 2.0 * np.pi * f0 / fs
    alpha = np.sin(w0) / (2.0 * Q)

    if ftype == "lowpass":
        b0 = (1.0 - np.cos(w0)) / 2.0
        b1 = 1.0 - np.cos(w0)
        b2 = (1.0 - np.cos(w0)) / 2.0
        a0 = 1.0 + alpha
        a1 = -2.0 * np.cos(w0)
        a2 = 1.0 - alpha
    elif ftype == "highpass":
        b0 = (1.0 + np.cos(w0)) / 2.0
        b1 = -(1.0 + np.cos(w0))
        b2 = (1.0 + np.cos(w0)) / 2.0
        a0 = 1.0 + alpha
        a1 = -2.0 * np.cos(w0)
        a2 = 1.0 - alpha
    else:  # peaking
        b0 = 1.0 + alpha * A
        b1 = -2.0 * np.cos(w0)
        b2 = 1.0 - alpha * A
        a0 = 1.0 + alpha / A
        a1 = -2.0 * np.cos(w0)
        a2 = 1.0 - alpha / A

    sos = np.array([[b0, b1, b2, a0, a1, a2]])
    return sos / a0


class StatefulBiquad:
    def __init__(self, sos: np.ndarray, channels: int):
        self.sos = sos
        self.channels = channels
        self.state = np.zeros((len(sos), channels, 2))

    def reset(self) -> None:
        self.state.fill(0)

    def process(self, x: np.ndarray) -> np.ndarray:
        out, self.state = sosfilt(self.sos, x, axis=1, zi=self.state)
        return out.astype(x.dtype, copy=False)


class EQ3Band:
    """EQ tradicional, cuatro bandas e isolator complementario real."""

    def __init__(self, sample_rate: int, channels: int = 2):
        self.sample_rate = sample_rate
        self.channels = channels
        self._settings = get_config()["effects"]
        self.mode = "traditional"
        self.low_db = self.mid_db = self.high_db = 0.0
        self.low_mid_db = self.high_mid_db = 0.0
        self._rebuild()

    def set_mode(self, mode: str) -> None:
        if mode not in self._settings["eq_modes"]:
            raise ValueError(f"Modo EQ no disponible: {mode}")
        self.mode = mode
        self.reset()

    def _isolator_gains(self) -> tuple[float, ...]:
        limit = self._settings["eq_limit_db"]
        return tuple(
            max(0.0, 1 + db / limit) if db <= 0 else 10 ** (db / 20)
            for db in (self.low_db, self.mid_db, self.high_db)
        )

    def _rebuild(self):
        if self.mode == "isolator":
            low, high = self._settings["isolator_crossover"]
            self._filters = (
                StatefulBiquad(
                    _biquad_sos(
                        low,
                        self._settings["filter_q"],
                        self.sample_rate,
                        ftype="lowpass",
                    ),
                    self.channels,
                ),
                StatefulBiquad(
                    _biquad_sos(
                        high,
                        self._settings["filter_q"],
                        self.sample_rate,
                        ftype="highpass",
                    ),
                    self.channels,
                ),
            )
            gains = self._isolator_gains()
        else:
            frequencies = (
                self._settings["four_band_frequencies"]
                if self.mode == "four_band"
                else self._settings["eq_frequencies"]
            )
            self._filters = (
                StatefulBiquad(
                    np.concatenate(
                        [
                            _biquad_sos(
                                frequency,
                                self._settings["eq_q"],
                                self.sample_rate,
                                getattr(self, f"{band}_db"),
                            )
                            for band, frequency in frequencies.items()
                        ]
                    ),
                    self.channels,
                ),
            )
            gains = ()
        self._processor = (self.mode, self._filters, gains)

    def set_band(self, band: str, db: float) -> None:
        valid = (
            self._settings["four_band_frequencies"]
            if self.mode == "four_band"
            else self._settings["eq_frequencies"]
        )
        if band not in valid:
            raise ValueError(f"Banda EQ desconocida: {band}")
        limit = self._settings["eq_limit_db"]
        setattr(self, f"{band}_db", max(-limit, min(limit, db)))
        if self.mode == "isolator":
            self._processor = (self.mode, self._filters, self._isolator_gains())
        else:
            self._rebuild()

    def reset(self):
        self.low_db = self.mid_db = self.high_db = 0.0
        self.low_mid_db = self.high_mid_db = 0.0
        self._rebuild()

    def process(self, data: np.ndarray) -> np.ndarray:
        mode, filters, gains = self._processor
        if mode == "isolator":
            low = filters[0].process(data)
            high = filters[1].process(data)
            middle = data - low - high
            return low * gains[0] + middle * gains[1] + high * gains[2]
        out = data
        for filter_ in filters:
            out = filter_.process(out)
        return out


class FilterLPF:
    def __init__(self, sample_rate: int, channels: int = 2):
        self.sample_rate = sample_rate
        self.channels = channels
        self.cutoff: float = get_config()["effects"]["lpf_hz"]
        self.resonance: float = get_config()["effects"]["filter_q"]
        self._filter = None
        self._rebuild()

    def _rebuild(self):
        sos = _biquad_sos(
            self.cutoff, max(self.resonance, 0.1), self.sample_rate, ftype="lowpass"
        )
        self._filter = StatefulBiquad(sos, self.channels)

    def set_cutoff(self, hz: float) -> None:
        self.cutoff = max(
            get_config()["effects"]["hpf_hz"], min(self.sample_rate / 2.0, hz)
        )
        self._rebuild()

    def process(self, data: np.ndarray) -> np.ndarray:
        if self._filter is None:
            return data
        return self._filter.process(data)

    def clear_state(self) -> None:
        self._filter.reset()


class FilterHPF:
    def __init__(self, sample_rate: int, channels: int = 2):
        self.sample_rate = sample_rate
        self.channels = channels
        self.cutoff: float = get_config()["effects"]["hpf_hz"]
        self.resonance: float = get_config()["effects"]["filter_q"]
        self._filter = None
        self._rebuild()

    def _rebuild(self):
        sos = _biquad_sos(
            self.cutoff, max(self.resonance, 0.1), self.sample_rate, ftype="highpass"
        )
        self._filter = StatefulBiquad(sos, self.channels)

    def set_cutoff(self, hz: float) -> None:
        self.cutoff = max(
            get_config()["effects"]["hpf_hz"], min(self.sample_rate / 2.0, hz)
        )
        self._rebuild()

    def process(self, data: np.ndarray) -> np.ndarray:
        if self._filter is None:
            return data
        return self._filter.process(data)

    def clear_state(self) -> None:
        self._filter.reset()


class Delay:
    def __init__(
        self, sample_rate: int, max_delay_sec: float | None = None, channels: int = 2
    ):
        self.sample_rate = sample_rate
        self.channels = channels
        settings = get_config()["effects"]
        self.time: float = settings["delay_seconds"]
        self.feedback: float = settings["delay_feedback"]
        self.mix: float = settings["delay_mix"]
        max_delay_sec = (
            settings["delay_max_seconds"] if max_delay_sec is None else max_delay_sec
        )
        self.max_delay_samples = int(max_delay_sec * sample_rate)
        self._buf = np.zeros((channels, self.max_delay_samples), dtype="float32")
        self._write_pos = 0

    def clear_state(self) -> None:
        self._buf.fill(0)
        self._write_pos = 0

    def process(self, data: np.ndarray) -> np.ndarray:
        if data.size == 0:
            return data
        frames = data.shape[1]
        delay_samples = int(self.time * self.sample_rate)
        delay_samples = max(1, min(delay_samples, self.max_delay_samples - 1))
        out = np.zeros_like(data, dtype="float32")
        # Cada tramo es menor que el retardo para respetar el feedback incluso
        # si el retardo configurado es más corto que el bloque de audio.
        for start in range(0, frames, delay_samples):
            count = min(delay_samples, frames - start)
            indices = (self._write_pos + np.arange(count)) % self.max_delay_samples
            read_indices = (indices - delay_samples) % self.max_delay_samples
            delayed = self._buf[:, read_indices]
            dry = data[:, start : start + count]
            out[:, start : start + count] = dry * (1.0 - self.mix) + delayed * self.mix
            self._buf[:, indices] = dry + delayed * self.feedback
            self._write_pos = (self._write_pos + count) % self.max_delay_samples
        return out


class ReverbConvolver:
    def __init__(
        self, sample_rate: int, channels: int = 2, block_size: int | None = None
    ):
        self.sample_rate = sample_rate
        self.channels = channels
        self.mix: float = get_config()["effects"]["reverb_mix"]
        self._build_ir()
        self._convolver = StreamingConvolver(
            self._ir, channels, block_size or get_config()["audio"]["block_size"]
        )

    def clear_state(self) -> None:
        self._convolver.clear_state()

    def _build_ir(self):
        settings = get_config()["effects"]
        length = max(1, int(settings["reverb_seconds"] * self.sample_rate))
        decay = np.exp(
            -np.arange(length) / (settings["reverb_decay_seconds"] * self.sample_rate)
        )
        noise = np.random.default_rng().standard_normal(length)
        ir = noise * decay
        ir /= max(np.sum(np.abs(ir)), np.finfo(np.float32).eps)
        self._ir = ir.astype("float32")

    def process(self, data: np.ndarray) -> np.ndarray:
        if data.size == 0:
            return data
        return self._convolver.process(data) * self.mix + data * (1.0 - self.mix)


@dataclass(frozen=True)
class FxState:
    active: frozenset[str]
    depth: float


class EffectsChain:
    def __init__(
        self, sample_rate: int, channels: int = 2, block_size: int | None = None
    ):
        self.sample_rate = sample_rate
        self.channels = channels
        self.eq = EQ3Band(sample_rate, channels)
        self.lpf = FilterLPF(sample_rate, channels)
        self.hpf = FilterHPF(sample_rate, channels)
        self.delay = Delay(sample_rate, channels=channels)
        self.reverb = ReverbConvolver(sample_rate, channels, block_size)
        from .modulation import Crusher, Flanger, Gate, Tremolo

        self.flanger = Flanger(sample_rate, channels)
        self.tremolo = Tremolo(sample_rate, channels)
        self.gate = Gate(sample_rate, channels)
        self.crusher = Crusher(sample_rate, channels)
        self._processors = {
            name: getattr(self, name)
            for name in (
                "lpf",
                "hpf",
                "delay",
                "reverb",
                "flanger",
                "tremolo",
                "gate",
                "crusher",
            )
        }
        self.enabled: bool = True
        self.bypass: bool = False
        self._launcher = get_config()["effects"]["launcher"]
        self.fx_names = tuple(self._launcher["catalog"])
        if set(self.fx_names) != set(self._processors):
            raise ValueError(
                "El catálogo FX no coincide con los procesadores disponibles"
            )
        self._fx_state = FxState(
            frozenset(self._launcher["initial_active"]), self._launcher["depth"]
        )
        self._fx_levels = {name: 0.0 for name in self.fx_names}

    @property
    def fx_depth(self) -> float:
        return self._fx_state.depth

    def set_fx_active(self, effect: str, active: bool) -> None:
        if effect not in self.fx_names:
            raise ValueError(f"Efecto desconocido: {effect}")
        state = self._fx_state
        effects = state.active | {effect} if active else state.active - {effect}
        self._fx_state = FxState(frozenset(effects), state.depth)

    def is_fx_active(self, effect: str) -> bool:
        return effect in self._fx_state.active

    def set_fx_depth(self, depth: float) -> None:
        if not np.isfinite(depth):
            raise ValueError("Intensidad de FX inválida")
        self._fx_state = FxState(self._fx_state.active, max(0.0, min(1.0, depth)))

    def configure_fx(self, active, depth: float) -> None:
        names = frozenset(active)
        if not names.issubset(self.fx_names) or not np.isfinite(depth):
            raise ValueError("Estado de FX inválido")
        self._fx_state = FxState(names, max(0.0, min(1.0, depth)))

    def all_fx_off(self) -> None:
        self._fx_state = FxState(frozenset(), self._fx_state.depth)

    def _fx_envelope(self, effect: str, target: float, frames: int) -> np.ndarray:
        previous = self._fx_levels[effect]
        milliseconds = self._launcher[
            "attack_ms" if target > previous else "release_ms"
        ]
        ramp_frames = max(1, round(milliseconds * self.sample_rate / 1000))
        step = 1.0 / ramp_frames
        amount = np.minimum(
            np.arange(1, frames + 1, dtype=np.float32) * step, abs(target - previous)
        )
        envelope = previous + amount * np.sign(target - previous)
        self._fx_levels[effect] = float(envelope[-1])
        return envelope

    def process(self, data: np.ndarray, include_eq: bool = True) -> np.ndarray:
        if not self.enabled or data.size == 0:
            return data
        out = data.copy()
        if include_eq:
            out = self.eq.process(out)
        state = self._fx_state
        for name, processor in self._processors.items():
            target = state.depth if name in state.active and not self.bypass else 0.0
            if target == 0.0 and self._fx_levels[name] == 0.0:
                continue
            processed = processor.process(out)
            envelope = self._fx_envelope(name, target, out.shape[1])
            out = out + (processed - out) * envelope
            if target == 0.0 and self._fx_levels[name] == 0.0:
                processor.clear_state()
        return out

    def reset(self):
        settings = get_config()["effects"]
        self.eq.reset()
        self.delay.mix = settings["delay_mix"]
        self.delay.time = settings["delay_seconds"]
        self.delay.feedback = settings["delay_feedback"]
        self.reverb.mix = settings["reverb_mix"]
        self.lpf.set_cutoff(settings["lpf_hz"])
        self.hpf.set_cutoff(settings["hpf_hz"])
        self.bypass = False
        self.all_fx_off()
        self.clear_state()

    def clear_state(self) -> None:
        for name in self._fx_levels:
            self._fx_levels[name] = 0.0
        for filter_ in self.eq._filters:
            filter_.reset()
        for processor in self._processors.values():
            processor.clear_state()
