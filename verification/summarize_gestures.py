"""Consolida evidencia ejecutada y huellas del bloque, sin certificar el EXE."""

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote


def main():
    root = Path(__file__).resolve().parents[1]
    evidence = root / "verification"
    prefix = "2026-12-21-gestures-"
    backup = evidence / "2026-12-21-before-performance-backend"
    manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    changed = []
    for relative, expected in manifest["files"].items():
        assert digest(backup / "source" / relative) == expected["sha256"], relative
        if digest(root / relative) != expected["sha256"]:
            changed.append(relative.replace("\\", "/"))
    preserved = [
        path
        for path in manifest["files"]
        if path.startswith(("audio\\", "controllers\\mappings\\", "themes\\"))
        or path
        in (
            "config.json",
            "branding.json",
            "ui\\hardware.py",
            "ui\\controls.py",
            "ui\\theme.py",
            "ui\\skins.py",
        )
    ]
    assert all(
        digest(root / path) == manifest["files"][path]["sha256"] for path in preserved
    )
    sources = [root / "main.py", root / "config.json", root / "branding.json"]
    for folder in (
        "audio",
        "backend",
        "controllers",
        "protocol",
        "ui",
        "utils",
        "tests",
    ):
        sources.extend((root / folder).rglob("*.py"))
    hashes = {
        str(path.relative_to(root)).replace("\\", "/"): digest(path)
        for path in sorted(sources)
    }
    tests = (evidence / (prefix + "full-suite-v2.log")).read_text(encoding="utf-8")
    match = re.search(r"Ran (\d+) tests in ([\d.]+)s\s+OK", tests)
    assert match, "Suite final no verde"
    checks = {}
    for name in ("lint", "format", "pip-check"):
        checks[name] = (
            (evidence / (prefix + name + ".log")).read_text(encoding="utf-8").strip()
        )
    assert "All checks passed!" in checks["lint"]
    assert "already formatted" in checks["format"]
    assert "No broken requirements" in checks["pip-check"]
    native_name = prefix + "native-final.json"
    native = json.loads((evidence / native_name).read_text(encoding="utf-8"))
    assert native["passed"] and native["underflows"] == 0
    assert native["audio_worker_exitcode"] == 0
    docs = [
        root / "README.md",
        root / "AGENTS.md",
        *sorted((root / "docs").glob("*.md")),
        root / "docs/design/2026-12-21-contrato-ui-local.md",
        root / "docs/design/2026-12-21-ui-nativa-y-biblioteca.md",
    ]
    links = 0
    missing = []
    for path in docs:
        for target in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            target = unquote(target.split("#", 1)[0].strip("<>"))
            if not target or re.match(r"^[a-zA-Z]+:", target):
                continue
            links += 1
            if not (path.parent / target).exists():
                missing.append(
                    dict(document=str(path.relative_to(root)), target=target)
                )
    assert not missing, missing
    report = dict(
        created_at=datetime.now().astimezone().isoformat(),
        scope="Shared FX/performance services, extracted MIDI, JSON actions and connection-owned gesture cleanup",
        tests=dict(
            passed=True,
            count=int(match[1]),
            seconds=float(match[2]),
            log=prefix + "full-suite-v2.log",
        ),
        checks=checks,
        native=dict(
            report=native_name,
            callbacks=native["callbacks"],
            underflows=native["underflows"],
            requests=native["requests"],
            geometry_identical=native["geometry"]["identical"],
        ),
        reviewer=dict(
            result="APPROVE", report=prefix + "review.md", supplemental_approve=True
        ),
        build=dict(
            executed=False, reason="EXE build remains explicitly suspended by user"
        ),
        backup_files_verified=len(manifest["files"]),
        preserved_audio_config_visual_mapping_files=len(preserved),
        changed_existing_files=changed,
        source_hashes=hashes,
        local_document_links_checked=links,
        broken_links=missing,
        limitations=[
            "Qt console remains embedded",
            "Hardware navigation, catalog/MIX and LED feedback remain in Qt",
            "No new physical MIDI or ASIO validation",
            "No long musical session or system-wide resource measurement",
            "accepted is not per-request applied ACK",
        ],
    )
    (evidence / (prefix + "summary.json")).write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "tests",
                    "checks",
                    "backup_files_verified",
                    "preserved_audio_config_visual_mapping_files",
                    "changed_existing_files",
                    "local_document_links_checked",
                )
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
