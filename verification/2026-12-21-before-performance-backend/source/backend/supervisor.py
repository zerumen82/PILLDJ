"""Arranque/adhesión al host: desconectar el frontend nunca lo termina."""

import os
import subprocess
import sys
import time
from pathlib import Path

from protocol.client import BackendClient
from protocol.windows_pipe import LocalStopSignal, default_endpoint, wait_process_exit
from utils.config import get_config


class BackendSupervisor:
    def __init__(
        self,
        *,
        endpoint=None,
        environment=None,
        no_audio=False,
        no_midi=False,
        cue_dir=None,
    ):
        self.endpoint = endpoint or default_endpoint()
        self.environment = environment
        self.no_audio, self.no_midi, self.cue_dir = no_audio, no_midi, cue_dir
        self.process, self.pid, self.host_mode = None, None, None
        self.settings = get_config()["backend"]["ipc"]

    def _probe(self, timeout):
        with BackendClient(self.endpoint, timeout=timeout) as client:
            hello = client.request("hello")
            if hello["kind"] != "result":
                raise RuntimeError(
                    "El host rechazó el saludo: " + str(hello["payload"])
                )
            self.pid = client.server_pid
            self.host_mode = hello["payload"]["host_mode"]
            return self.pid

    def start(self):
        try:
            return self._probe(self.settings["io_poll_seconds"])
        except TimeoutError:
            pass
        if self.process is not None:
            raise RuntimeError("Supervisor ya iniciado; el host no responde")
        if getattr(sys, "frozen", False):
            raise RuntimeError(
                "Host externo de distribución pendiente de build autorizado"
            )
        arguments = [sys.executable, "-m", "backend.host", "--endpoint", self.endpoint]
        if self.no_audio:
            arguments.append("--no-audio")
        if self.no_midi:
            arguments.append("--no-midi")
        if self.cue_dir is not None:
            arguments.extend(("--cue-dir", str(self.cue_dir)))
        self.process = subprocess.Popen(
            arguments,
            cwd=Path(__file__).resolve().parents[1],
            env=self.environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        deadline = time.perf_counter() + self.settings["startup_timeout_seconds"]
        while time.perf_counter() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError(
                    f"El host terminó durante el arranque: {self.process.returncode}; consultar el log local"
                )
            try:
                return self._probe(self.settings["io_poll_seconds"])
            except TimeoutError:
                continue
        raise TimeoutError("Arranque agotado; el proceso se conserva para inspección")

    def stop(self):
        if self.pid is None:
            # Un arranque incompleto puede haber creado ya el evento de parada.
            if self.process is None or self.process.poll() is not None:
                return
            self.pid = self.process.pid
        if self.process is not None and self.process.poll() is not None:
            return
        if self.host_mode not in (None, "standalone"):
            raise RuntimeError("El host integrado se cierra desde su consola Qt")
        try:
            with LocalStopSignal(self.endpoint) as signal:
                signal.set()
        except OSError as exc:
            if getattr(exc, "winerror", None) != 2:
                raise
            # Puede estar ya cerrado por otro supervisor; verificar el PID real.
        wait_process_exit(self.pid, self.settings["close_timeout_seconds"])
        if self.process is not None:
            self.process.wait(timeout=self.settings["close_timeout_seconds"])
