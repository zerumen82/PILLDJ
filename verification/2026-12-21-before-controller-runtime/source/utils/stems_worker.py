"""Proceso externo: solo depende del entorno de separación autorizado.

No importar módulos del reproductor: este archivo también se distribuye como
recurso ejecutable mediante el Python externo, sin torch dentro del EXE.
"""

import argparse
import hashlib
import json
import time
from fractions import Fraction
from pathlib import Path


def fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_model(settings: dict, setup: bool):
    import numpy as np
    import torch
    import yaml
    from demucs.htdemucs import HTDemucs
    from demucs.pretrained import REMOTE_ROOT, _parse_remote_files, get_model

    repository = Path(settings["repository"])
    repository.mkdir(parents=True, exist_ok=True)
    name = settings["model"]
    definition = REMOTE_ROOT / f"{name}.yaml"
    bag = yaml.safe_load(definition.read_text(encoding="utf-8"))
    remote = _parse_remote_files(REMOTE_ROOT / "files.txt")
    checksums = {}
    for signature in bag["models"]:
        url = remote[signature]
        filename = url.rsplit("/", 1)[-1]
        prefix = filename.split("-", 1)[1].split(".", 1)[0]
        checkpoint = repository / filename
        if not checkpoint.is_file():
            if not setup:
                raise FileNotFoundError("HTDemucs no preparado; ejecutar setup primero")
            temporary = checkpoint.with_suffix(".download")
            torch.hub.download_url_to_file(url, temporary, hash_prefix=prefix)
            temporary.replace(checkpoint)
        checksum = fingerprint(checkpoint)
        if not checksum.startswith(prefix):
            raise ValueError(f"Checksum incorrecto del modelo: {checkpoint}")
        checksums[filename] = checksum
    (repository / definition.name).write_text(
        definition.read_text(encoding="utf-8"), encoding="utf-8"
    )
    # El checkpoint oficial serializa su clase. Se permite esa clase concreta;
    # no se desactiva weights_only para checkpoints arbitrarios.
    with torch.serialization.safe_globals(
        [
            HTDemucs,
            Fraction,
            np.dtype,
            type(np.dtype(np.float64)),
            (np._core.multiarray.scalar, "numpy.core.multiarray.scalar"),
        ]
    ):
        model = get_model(name, repo=repository)
    return model, checksums


def execute(job: dict) -> dict:
    import numpy as np
    import soundfile as sf
    import torch
    from demucs.apply import apply_model
    from torchaudio.functional import resample

    started = time.monotonic()
    settings = job["settings"]
    torch.set_num_threads(settings["cpu_threads"])
    model, checksums = load_model(settings, job.get("setup", False))
    requested = settings["device"]
    device = "cuda" if requested == "auto" and torch.cuda.is_available() else requested
    if device == "auto":
        device = "cpu"
    model.to(device).eval()
    report = {
        "model": settings["model"],
        "model_checksums": checksums,
        "device": device,
        "device_name": torch.cuda.get_device_name(0) if device == "cuda" else "CPU",
        "torch": torch.__version__,
        "sources": list(model.sources),
    }
    if "source" in job:
        source = Path(job["source"]).resolve(strict=True)
        source_hash = fingerprint(source)
        audio, rate = sf.read(source, dtype="float32", always_2d=True)
        if not audio.size or not np.isfinite(audio).all():
            raise ValueError("El audio está vacío o contiene muestras no finitas")
        if audio.shape[1] == 1:
            audio = np.repeat(audio, 2, axis=1)
        audio = np.ascontiguousarray(audio[:, : model.audio_channels].T)
        waveform = torch.from_numpy(audio)
        if rate != model.samplerate:
            waveform = resample(waveform, rate, model.samplerate)
        target = waveform.clone()
        reference = waveform.mean(0)
        offset, scale = (
            reference.mean(),
            reference.std().clamp_min(torch.finfo(waveform.dtype).eps),
        )
        waveform = (waveform - offset) / scale
        if device == "cuda":
            torch.cuda.reset_peak_memory_stats()
        with torch.inference_mode():
            estimates = apply_model(
                model,
                waveform[None],
                device=device,
                shifts=settings["shifts"],
                split=True,
                overlap=settings["overlap"],
                segment=settings["segment_seconds"],
                progress=True,
                num_workers=0,
            )[0].cpu()
        estimates = estimates * scale + offset / len(model.sources)
        # Se asigna el residuo a 'other' para reconstrucción neutra, sin
        # normalizar cada fuente de forma independiente ni modificar su fase.
        estimates[model.sources.index("other")] += target - estimates.sum(0)
        if not torch.isfinite(estimates).all():
            raise ValueError("La separación produjo muestras no finitas")
        if fingerprint(source) != source_hash:
            raise ValueError("El archivo de origen cambió durante la separación")
        destination = Path(job["destination"])
        destination.mkdir(parents=True, exist_ok=True)
        paths = {}
        file_checksums = {}
        for name, samples in zip(model.sources, estimates.numpy(), strict=True):
            path = destination / f"{name}.wav"
            sf.write(path, samples.T, model.samplerate, subtype="FLOAT")
            paths[name] = path.name
            file_checksums[name] = fingerprint(path)
        report.update(
            source=str(source),
            source_sha256=source_hash,
            sample_rate=model.samplerate,
            frames=target.shape[-1],
            files=paths,
            file_sha256=file_checksums,
            reconstruction_max_error=float((target - estimates.sum(0)).abs().max()),
            mixture_consistency="residual_to_other",
            peak_gpu_bytes=torch.cuda.max_memory_allocated() if device == "cuda" else 0,
        )
    report["elapsed_seconds"] = time.monotonic() - started
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("job", type=Path)
    args = parser.parse_args()
    job = json.loads(args.job.read_text(encoding="utf-8-sig"))
    result = execute(job)
    output = Path(job["report"])
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, indent=2), encoding="utf-8")
    temporary.replace(output)


if __name__ == "__main__":
    main()
