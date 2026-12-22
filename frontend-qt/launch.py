"""Arranca la muestra Qt Quick y se adhiere al único host local de PILLDJ."""

import argparse
import json
import logging
import multiprocessing
import os
import subprocess
import sys
import tempfile
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stop-host", action="store_true")
    arguments = parser.parse_args()
    from backend.supervisor import BackendSupervisor
    from utils.config import get_config
    from utils.identity import data_directory, environment_value

    supervisor = BackendSupervisor()
    if arguments.stop_host:
        # Probe only: an explicit stop must never start another host.
        supervisor._probe(get_config()["backend"]["ipc"]["request_timeout_seconds"])
        supervisor.stop()
        return 0
    executable = ROOT / "frontend-qt/build/Release/pilldj_quick.exe"
    sdk = ROOT / ".tools/qt/6.12.1"
    if not executable.exists() or not (sdk / "bin/Qt6Quick.dll").exists():
        raise RuntimeError("Falta el build de desarrollo o el SDK Qt aprobado")
    log_settings = get_config()["logging"]
    log_base = Path(environment_value("DATA_DIR", data_directory()))
    log_base.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_base / ("frontend-qt-" + log_settings["filename"]),
        maxBytes=log_settings["max_bytes"],
        backupCount=log_settings["backup_count"],
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger = logging.getLogger("pilldj.quick")
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    logger.propagate = False
    supervisor.start()
    environment = os.environ.copy()
    environment["PATH"] = str(sdk / "bin") + ";" + environment["PATH"]
    environment["QT_PLUGIN_PATH"] = str(sdk / "plugins")
    environment["QML_IMPORT_PATH"] = str(sdk / "qml")
    # Python resolves/validates partial PILLDJ_CONFIG overrides once; both sides
    # see the resulting values rather than the frontend guessing defaults.
    with tempfile.TemporaryDirectory(prefix="pilldj-quick-config-") as temporary:
        resolved_config = Path(temporary) / "config.json"
        resolved_config.write_text(json.dumps(get_config()), encoding="utf-8")
        logger.info("Iniciando frontend contra host PID %s", supervisor.pid)
        child = subprocess.Popen(
            [
                str(executable),
                "--root",
                str(ROOT),
                "--config",
                str(resolved_config),
                "--endpoint",
                supervisor.endpoint,
            ],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            for line in child.stderr:
                logger.warning(line.rstrip())
            returncode = child.wait()
            logger.info("Frontend cerrado con código %s; host se conserva", returncode)
        finally:
            child.stderr.close()
            handler.close()
            logger.removeHandler(handler)
    return returncode


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
