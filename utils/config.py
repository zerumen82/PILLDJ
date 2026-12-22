"""Configuración local y recursos compartidos por Python y el ejecutable."""

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

from .identity import environment_value
from .resources import resource_path


@lru_cache(maxsize=1)
def get_config() -> dict[str, Any]:
    default_path = resource_path("config.json")
    with default_path.open(encoding="utf-8") as source:
        config = json.load(source)
    path = Path(environment_value("CONFIG", default_path))
    if path.resolve() != default_path.resolve():
        with path.open(encoding="utf-8") as source:
            overrides = json.load(source)
        _merge_config(config, overrides)
        legacy = overrides.get("effects", {}).get("launcher", {}).get("pads")
        if legacy:
            _merge_config(config["effects"]["launcher"]["catalog"], legacy)
        rpm = overrides.get("appearance", {}).get("metrics", {}).get("rotation_rpm")
        if rpm is not None and "vinyl_rpm" not in overrides.get("transport", {}):
            config["transport"]["vinyl_rpm"] = rpm
    audio = config["audio"]
    ipc = config["backend"]["ipc"]
    if (
        type(ipc["enabled"]) is not bool
        or type(ipc["max_sessions"]) is not int
        or ipc["max_sessions"] <= 0
        or any(
            type(value) not in (int, float) or not math.isfinite(value) or value <= 0
            for key, value in ipc.items()
            if key not in ("enabled", "max_sessions")
        )
    ):
        raise ValueError("Configuración IPC inválida")
    if any(
        type(config["ui"][key]) is not int or config["ui"][key] <= 0
        for key in ("volume_steps_per_unit", "crossfade_steps")
    ):
        raise ValueError("Resolución de controles inválida")
    coordinator = config["backend"]["coordinator"]
    if (
        type(coordinator["queue_size"]) is not int
        or coordinator["queue_size"] <= 0
        or any(
            type(value) not in (int, float) or not math.isfinite(value) or value <= 0
            for key, value in coordinator.items()
            if key != "queue_size"
        )
    ):
        raise ValueError("Configuración del coordinador inválida")
    protocol = config["backend"]["protocol"]
    if (
        type(config["backend"]["request_history_size"]) is not int
        or config["backend"]["request_history_size"] <= 0
        or any(type(value) is not int or value <= 0 for value in protocol.values())
        or protocol["read_chunk_bytes"] < 4
        or protocol["max_message_bytes"] >= 2**32
    ):
        raise ValueError("Límites del protocolo de backend inválidos")
    period = audio["timer_resolution_ms"]
    if period is not None and (type(period) is not int or period <= 0):
        raise ValueError("Resolución temporal Windows inválida")
    if audio["execution_mode"] not in ("process", "in_process"):
        raise ValueError("Modo de ejecución de audio inválido")
    if any(
        type(value) not in (int, float) or not math.isfinite(value) or value <= 0
        for value in audio["process"].values()
    ):
        raise ValueError("Tiempos del proceso de audio inválidos")
    interval = audio["python_switch_interval_seconds"]
    utilization = audio["max_callback_utilization"]
    if (
        type(interval) not in (int, float)
        or not math.isfinite(interval)
        or interval <= 0
        or type(utilization) not in (int, float)
        or not math.isfinite(utilization)
        or not 0 < utilization < 1
    ):
        raise ValueError("Margen o intervalo de audio inválido")
    if any(
        type(audio[key]) is not bool
        for key in ("prefer_default_wasapi", "wasapi_auto_convert")
    ):
        raise ValueError("Preferencias WASAPI inválidas")
    latency = audio["latency"]
    if not (isinstance(latency, str) and latency in ("low", "high")) and not (
        type(latency) in (int, float) and math.isfinite(latency) and latency >= 0
    ):
        raise ValueError("Latencia de audio inválida")
    if any(
        type(audio[key]) is not int or audio[key] <= 0
        for key in ("diagnostic_blocks", "diagnostic_refresh_ms")
    ):
        raise ValueError("Diagnóstico de audio inválido")
    if audio["sample_rate"] <= 0 or audio["block_size"] <= 0 or audio["channels"] <= 0:
        raise ValueError(f"Configuración de audio inválida: {path}")
    physical = audio["output_channels"]
    if physical is not None and (type(physical) is not int or physical <= 0):
        raise ValueError("Número de canales físicos inválido")
    routing = audio["master_channels"]
    if routing is not None and (
        not isinstance(routing, list)
        or len(routing) != audio["channels"]
        or any(type(channel) is not int or channel < 0 for channel in routing)
        or len(set(routing)) != len(routing)
        or (physical is not None and max(routing) >= physical)
    ):
        raise ValueError("Ruta master incompatible con el stream")
    modulation = config["effects"]["modulation"]
    if any(
        type(value) not in (int, float) or not math.isfinite(value)
        for group in modulation.values()
        for value in group.values()
    ):
        raise ValueError("Los parámetros de modulación deben ser finitos")
    flanger, gate, crusher, tremolo = (
        modulation[name] for name in ("flanger", "gate", "crusher", "tremolo")
    )
    if (
        flanger["rate_hz"] <= 0
        or flanger["depth_ms"] < 0
        or flanger["delay_ms"] - flanger["depth_ms"] < 1000 / audio["sample_rate"]
        or not 0 <= flanger["mix"] <= 1
        or not 0 <= flanger["stereo_phase"] <= 1
        or gate["rate_hz"] <= 0
        or gate["edge_ms"] <= 0
        or not 0 < 2 * gate["edge_ms"] * gate["rate_hz"] / 1000 < gate["duty"] < 1
        or type(crusher["bits"]) is not int
        or not 2 <= crusher["bits"] <= 24
        or type(crusher["hold_samples"]) is not int
        or crusher["hold_samples"] < 1
        or tremolo["rate_hz"] <= 0
        or not 0 <= tremolo["depth"] <= 1
    ):
        raise ValueError("Parámetros de modulación fuera de rango")
    transport = config["transport"]
    if any(
        type(value) not in (int, float) or not math.isfinite(value)
        for key, value in transport.items()
        if key not in ("default_mode", "slip_default")
    ):
        raise ValueError("Parámetros de jog no finitos")
    if (
        transport["vinyl_rpm"] <= 0
        or transport["scratch_max_rate"] <= 0
        or transport["transition_ms"] < 0
        or transport["settle_frames"] <= 0
        or transport["nudge_timeout_ms"] <= 0
        or not 0 <= transport["nudge_limit"] < 1
        or transport["nudge_per_turn"] < 0
        or not 0
        < transport["center_deadzone_ratio"]
        < transport["touch_radius_ratio"]
        <= 1
        or transport["default_mode"] not in ("vinyl", "cd")
        or type(transport["slip_default"]) is not bool
    ):
        raise ValueError("Parámetros de jog fuera de rango")
    performance = config["performance"]
    hardware = config["appearance"]["hardware"]
    if (
        type(hardware["ready_emission_scale"]) not in (int, float)
        or not math.isfinite(hardware["ready_emission_scale"])
        or not 0 < hardware["ready_emission_scale"] < 1
        or type(hardware["label_glow_radius"]) not in (int, float)
        or not math.isfinite(hardware["label_glow_radius"])
        or hardware["label_glow_radius"] < 0
        or type(hardware["encoder_steps_per_turn"]) is not int
        or hardware["encoder_steps_per_turn"] <= 0
        or type(hardware["encoder_drag_step_px"]) is not int
        or hardware["encoder_drag_step_px"] <= 0
        or any(
            type(hardware[key]) is not int or not 0 <= hardware[key] <= 255
            for key in ("ready_rim_alpha", "label_glow_alpha", "chassis_shade_alpha")
        )
    ):
        raise ValueError("Iluminación del hardware fuera de rango")
    if len(performance["hotcue_colors"]) != performance["hotcue_slots"] or any(
        key not in config["appearance"]["palette"]
        for key in performance["hotcue_colors"]
    ):
        raise ValueError(
            "Paleta Hot Cue incompatible con los slots o colores disponibles"
        )
    lengths = performance["loop_lengths_beats"]
    auto_sizes = performance["autoloop_sizes_beats"]
    if (
        not auto_sizes
        or any(
            type(value) not in (int, float) or not math.isfinite(value) or value <= 0
            for value in auto_sizes
        )
        or any(
            not math.isclose(right, left * 2)
            for left, right in zip(auto_sizes, auto_sizes[1:])
        )
        or performance["autoloop_default_beats"] not in auto_sizes
        or any(
            bank.get("active_color", bank["color"])
            not in config["appearance"]["palette"]
            for bank in performance["banks"].values()
        )
    ):
        raise ValueError("Tamaños AUTOLOOP o colores activos inválidos")
    numeric = (
        "loop_edge_ms",
        "sample_edge_ms",
        "sample_max_seconds",
        "sample_gain",
        "sample_bank_max_mb",
    )
    if (
        type(performance["hotcue_slots"]) is not int
        or performance["hotcue_slots"] <= 0
        or len(lengths) != performance["hotcue_slots"]
        or any(
            type(value) not in (int, float) or not math.isfinite(value) or value <= 0
            for value in lengths
        )
        or any(right <= left for left, right in zip(lengths, lengths[1:]))
        or any(
            type(performance[key]) not in (int, float)
            or not math.isfinite(performance[key])
            for key in numeric
        )
        or min(performance["loop_edge_ms"], performance["sample_edge_ms"]) < 0
        or min(performance["sample_max_seconds"], performance["sample_bank_max_mb"])
        <= 0
        or not 0 <= performance["sample_gain"] <= 1
        or type(performance["slicer_beats_per_slice"]) is not int
        or performance["slicer_beats_per_slice"] <= 0
        or set(performance["banks"]) != {"hotcue", "loop", "slicer", "sampler"}
        or any(
            bank["color"] not in config["appearance"]["palette"]
            for bank in performance["banks"].values()
        )
    ):
        raise ValueError("Parámetros de performance inválidos")
    library = config["library"]
    overlay = library["overlay"]
    if (
        not isinstance(overlay["shortcut"], str)
        or not overlay["shortcut"].strip()
        or type(overlay["close_after_load"]) is not bool
        or any(
            type(overlay[key]) is not int or overlay[key] < 0
            for key in ("padding", "spacing")
        )
        or type(overlay["minimum_search_width"]) is not int
        or overlay["minimum_search_width"] <= 0
    ):
        raise ValueError("Configuración de biblioteca desplegable inválida")
    timeout = library["database_timeout_seconds"]
    if (
        type(timeout) not in (int, float)
        or not math.isfinite(timeout)
        or timeout <= 0
        or any(
            type(library[key]) is not int or library[key] <= 0
            for key in ("tree_initial_width", "table_initial_width")
        )
    ):
        raise ValueError("Tiempos/tamaños de biblioteca inválidos")
    database = library["database"]
    if (
        not isinstance(database, str)
        or not database
        or Path(database).is_absolute()
        or ".." in Path(database).parts
    ):
        raise ValueError("Ruta de biblioteca inválida")
    if (
        type(library["header_precision"]) is not int
        or library["header_precision"] <= 0
        or type(config["analysis"]["cache_version"]) is not int
        or config["analysis"]["cache_version"] <= 0
    ):
        raise ValueError("Configuración de caché/tablas inválida")
    if (
        type(library["scan_batch_size"]) is not int
        or library["scan_batch_size"] <= 0
        or any(
            type(library[key]) is not int or library[key] <= 0
            for key in ("job_queue_size", "query_page_size")
        )
        or type(library["minimum_visible_rows"]) is not int
        or library["minimum_visible_rows"] <= 0
        or type(library["follow_symlinks"]) is not bool
        or not library["extensions"]
        or any(
            not isinstance(extension, str) or not extension.startswith(".")
            for extension in library["extensions"]
        )
    ):
        raise ValueError("Parámetros de biblioteca inválidos")
    if any(
        type(config["controllers"][key]) not in (int, float)
        or not math.isfinite(config["controllers"][key])
        or config["controllers"][key] <= 0
        for key in ("feedback_seconds", "startup_seconds", "join_seconds")
    ):
        raise ValueError("Tiempos de controladoras inválidos")
    return config


def _merge_config(base: dict, overrides: dict) -> None:
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge_config(base[key], value)
        else:
            base[key] = value
