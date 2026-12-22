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
    prefix = "2026-12-21-controller-"
    backup = evidence / "2026-12-21-before-controller-runtime"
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
    old_config = json.loads((backup / "source/config.json").read_text(encoding="utf-8"))
    current_config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    assert all(
        current_config[key] == value
        for key, value in old_config.items()
        if key != "controllers"
    )
    assert all(
        current_config["controllers"][key] == value
        for key, value in old_config["controllers"].items()
    )
    assert set(current_config["controllers"]) - set(old_config["controllers"]) == {
        "feedback_seconds",
        "startup_seconds",
    }
    config_keys = []

    def collect_keys(value, prefix=""):
        for key, item in value.items():
            path = prefix + "." + key if prefix else key
            if isinstance(item, dict):
                collect_keys(item, path)
            else:
                config_keys.append(path)

    collect_keys(current_config)
    config_docs = (root / "docs/configuracion.md").read_text(encoding="utf-8")
    assert all("`" + key + "`" in config_docs for key in config_keys)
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
    tests = (evidence / (prefix + "full-suite-final.log")).read_text(encoding="utf-8")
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
    controllers = native["controller_runtime"]
    assert controllers["all_on_io_thread"] and controllers["shutdown_off"]
    assert not controllers["physical_midi_ports_opened"]
    assert controllers["qt_blocked_probe"]["feedback_off"]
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
            if (
                not (path.parent / target).exists()
                and (path.parent / target).resolve()
                != (evidence / (prefix + "summary.json")).resolve()
            ):
                missing.append(
                    dict(document=str(path.relative_to(root)), target=target)
                )
    assert not missing, missing
    report = dict(
        created_at=datetime.now().astimezone().isoformat(),
        scope="Backend navigation and MIDI load, canonical view selection, independent controller I/O/feedback and error-reporting shutdown",
        tests=dict(
            passed=True,
            count=int(match[1]),
            seconds=float(match[2]),
            log=prefix + "full-suite-final.log",
        ),
        checks=checks,
        native=dict(
            report=native_name,
            callbacks=native["callbacks"],
            underflows=native["underflows"],
            requests=native["backend_api"]["framed_requests"],
            geometry_identical=native["overlay"]["console_before"]
            == native["overlay"]["console_expanded"]
            == native["overlay"]["console_closed"],
            mix_saved_while_qt_blocked=native["backend_api"]["library_blocked_probe"][
                "saved"
            ]["mix_revision"]
            == native["backend_api"]["library_blocked_probe"]["saved"][
                "saved_mix_revision"
            ],
        ),
        controller_checks=dict(
            all_messages_on_io_thread=controllers["all_on_io_thread"],
            shutdown_off=controllers["shutdown_off"],
            qt_blocked_probe=controllers["qt_blocked_probe"],
            physical_midi_ports_opened=False,
        ),
        reviewer=dict(result="APPROVE", report=prefix + "review.md"),
        build=dict(
            executed=False, reason="EXE build remains explicitly suspended by user"
        ),
        backup_files_verified=len(manifest["files"]),
        documented_configuration_parameters=len(config_keys),
        non_controller_configuration_unchanged=True,
        preserved_audio_config_visual_mapping_files=len(preserved),
        changed_existing_files=changed,
        source_hashes=hashes,
        local_document_links_checked=links,
        broken_links=missing,
        limitations=[
            "Qt console remains embedded",
            "Physical browse encoder mapping remains unverified and disabled",
            "Feedback verified with QA sink, not new live hardware validation",
            "No new physical MIDI or ASIO validation",
            "No long musical session or system-wide resource measurement",
            "accepted is neither per-request applied ACK nor disk commit ACK",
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
