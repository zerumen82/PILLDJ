"""Compara evidencia ejecutada; falla si no hubo restauración real del EXE."""

import hashlib
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parent.parent
evidence = root / "verification"


def load(name):
    return json.loads((evidence / name).read_text(encoding="utf-8-sig"))


reports = [
    load(name)
    for name in ("cues-python.json", "cues-exe-first.json", "cues-exe-restart.json")
]
comparisons = []
for before, after in zip(reports, reports[1:]):
    assert before["passed"] and after["passed"], "Runtime falló"
    assert (
        before["hotcue_keys"] == after["hotcue_keys"]
    ), "Cambió el contenido de fixtures"
    assert (
        before["hotcue_frames"] == after["restored_hotcue_frames"]
    ), "No recuperó exactamente los 16 puntos"
    assert all(
        point is not None
        for points in after["restored_hotcue_frames"].values()
        for point in points
    )
    comparisons.append(
        {
            "before": before["screenshot"],
            "after": after["screenshot"],
            "all_16_frames_equal": True,
        }
    )

stems = load("cues-stems.json")
assert stems["passed"], "Regresión de stems"
test_bytes = (evidence / "tests-hotcues-release.log").read_bytes()
test_log = test_bytes.decode(
    "utf-16" if test_bytes.startswith(b"\xff\xfe") else "utf-8", errors="replace"
)
assert re.search(r"Ran 95 tests", test_log) and test_log.rstrip().endswith(
    "OK"
), "Suite falló"
binary = root / "dist" / "PILLDJ.exe"
identity = load("hotcues-windows-identity.json")
assert (
    identity["ProductName"] == "PILLDJ" and identity["OriginalFilename"] == "PILLDJ.exe"
)
summary = {
    "project": "PILLDJ",
    "stage": "Hot Cues persistentes",
    "canonical_root": str(root),
    "exe": str(binary),
    "exe_bytes": binary.stat().st_size,
    "exe_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
    "windows_identity": identity,
    "tests_passed": 95,
    "test_log": "tests-hotcues-release.log",
    "lint_log": "lint-hotcues.log",
    "build_log": "build-hotcues-release.log",
    "cross_process_comparisons": comparisons,
    "native_reports": [
        {
            "file": name,
            "passed": report["passed"],
            "callbacks": report["playback_callbacks"],
            "underflows": report["underflows_total"],
            "window": report["window"],
        }
        for name, report in zip(
            ("cues-exe-first.json", "cues-exe-restart.json"), reports[1:]
        )
    ],
    "stems_report": "cues-stems.json",
    "stems_passed": stems["passed"],
    "review_independent": "PENDING - no APPROVE",
    "human_musical_listening": "PENDING",
    "limits": [
        "Sin sincronización visual de pads ya cargados",
        "Edición en una sola instancia",
        "Cambiar bytes/etiquetas crea otra identidad",
        "Cierre forzado puede perder cambios pendientes",
        "Metadatos corruptos protegidos contra sobrescritura; aviso en UI/log",
    ],
}
(evidence / "final-hotcues-summary.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
)
print(json.dumps(summary, indent=2, ensure_ascii=False))
