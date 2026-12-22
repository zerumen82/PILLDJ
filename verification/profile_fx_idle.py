"""Medición offline reproducible; no abre audio ni mide underflows físicos."""

import hashlib
import json
import platform
import sys
from pathlib import Path
from time import perf_counter

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audio.effects import EffectsChain
from utils.config import get_config


def main():
    settings = get_config()["audio"]
    rate, frames, channels = (settings[k] for k in ("sample_rate", "block_size", "channels"))
    seconds = np.arange(frames) / rate
    fixture = np.tile((0.1 * np.sin(2 * np.pi * 997 * seconds)).astype("float32"), (channels, 1))
    result = dict(kind="offline DSP microbenchmark, not physical audio", python=platform.python_version(),
                  sample_rate=rate, block_size=frames, channels=channels, decks=2,
                  block_budget_ms=1000 * frames / rate, fixture="synthetic 997 Hz tone, 0.1 amplitude",
                  source_sha256=hashlib.sha256(Path("audio/effects.py").read_bytes()).hexdigest(), cases={})
    for label, names in (("all_fx_off", ()), ("four_fx_on", ("delay", "reverb", "flanger", "crusher"))):
        chains = [EffectsChain(rate, channels) for _ in range(2)]
        for chain in chains:
            chain.configure_fx(names, 0.7)
        elapsed = []
        for iteration in range(72):
            start = perf_counter()
            outputs = [chain.process(fixture) for chain in chains]
            duration = (perf_counter() - start) * 1000
            assert all(np.isfinite(output).all() for output in outputs)
            if iteration >= 8:
                elapsed.append(duration)
        result["cases"][label] = dict(repeats=len(elapsed), p50_ms=float(np.median(elapsed)),
                                           p95_ms=float(np.percentile(elapsed, 95)), max_ms=max(elapsed))
    Path(sys.argv[1]).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["cases"], indent=2))


if __name__ == "__main__":
    main()
