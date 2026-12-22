"""Host real sin Qt: audio físico, desconexión de cliente y parada con evidencia."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.supervisor import BackendSupervisor
from protocol.client import BackendClient
from protocol.windows_pipe import wait_process_exit


def main():
    report_path, track = (Path(value).resolve() for value in sys.argv[1:3])
    root = report_path.with_name(report_path.stem + "-files")
    root.mkdir(exist_ok=True)
    environment = dict(
        os.environ,
        PILLDJ_LIBRARY_DB=str(root / "library.sqlite3"),
        PILLDJ_DATA_DIR=str(root / "logs"),
    )
    supervisor = BackendSupervisor(
        endpoint="\\\\.\\pipe\\pilldj-host-native-" + uuid4().hex,
        environment=environment,
        no_midi=True,
        cue_dir=root / "cues",
    )
    report = dict(
        passed=False,
        source="Windows standalone host, physical audio, labeled QA fixture",
        midi_ports_opened=False,
        errors=[],
    )
    try:
        report["host_pid"] = supervisor.start()
        with BackendClient(supervisor.endpoint) as client:
            report["hello"] = client.request("hello")
            client.request("load_track", deck="A", path=str(track))
            deadline = time.perf_counter() + 30
            while time.perf_counter() < deadline:
                state = client.request("get_state")["payload"]
                a = state["decks"]["A"]
                if a["track_id"] is not None:
                    break
                time.sleep(0.02)
            else:
                raise TimeoutError("Carga real agotada")
            client.request(
                "transport",
                deck="A",
                operation="play",
                generation=a["generation"],
                track_id=a["track_id"],
            )
            while time.perf_counter() < deadline:
                state = client.request("get_state")["payload"]
                a = state["decks"]["A"]
                if (
                    state["audio"]["running"]
                    and a["rendered_playing"]
                    and (a["position_seconds"] or 0) > 0.3
                    and (a["rms"] or 0) > 0
                ):
                    break
                time.sleep(0.02)
            else:
                raise TimeoutError("El host no confirmó audio renderizado real")
            report["before_disconnect"] = state
        children = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                f"@(Get-CimInstance Win32_Process -Filter 'ParentProcessId = {supervisor.pid}' | Select-Object ProcessId,Name,CommandLine) | ConvertTo-Json -Compress",
            ],
            text=True,
            encoding="utf-8",
        )
        children = json.loads(children) if children.strip() else []
        if isinstance(children, dict):
            children = [children]
        report["child_processes"] = children
        script = "from protocol.client import BackendClient; import os,sys; c=BackendClient(sys.argv[1]); c.request('hello'); os._exit(0)"
        subprocess.run(
            [sys.executable, "-c", script, supervisor.endpoint], check=True, timeout=15
        )
        attached = BackendSupervisor(endpoint=supervisor.endpoint)
        report["reattached_pid"] = attached.start()
        if (
            report["reattached_pid"] != report["host_pid"]
            or attached.process is not None
        ):
            raise AssertionError("Se creó otro host al reconectar")
        time.sleep(0.2)
        with BackendClient(supervisor.endpoint) as client:
            client.request("hello")
            report["after_client_exit"] = client.request("get_state")["payload"]
        after = report["after_client_exit"]
        if not after["audio"]["running"] or not after["decks"]["A"]["rendered_playing"]:
            raise AssertionError("El audio se detuvo al desaparecer el cliente")
        if after["decks"]["A"]["position_seconds"] <= a["position_seconds"]:
            raise AssertionError("La posición no avanzó durante la desconexión")
        stopped_at = time.perf_counter()
        attached.stop()
        supervisor.process.wait(timeout=15)
        report["host_exitcode"] = supervisor.process.returncode
        for child in children:
            wait_process_exit(child["ProcessId"], 10)
        report["children_exited"] = True
        report["stop_seconds"] = time.perf_counter() - stopped_at
        if report["host_exitcode"] != 0:
            raise AssertionError("Host terminó con error")
        report["passed"] = True
    except Exception as exc:
        report["errors"].append(str(exc))
    finally:
        try:
            supervisor.stop()
        except Exception as exc:
            report["errors"].append("Cierre: " + str(exc))
            report["passed"] = False
        report_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
