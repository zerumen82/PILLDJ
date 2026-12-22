"""Host opcional sin Qt. La consola actual conserva su host integrado."""

import argparse
import logging
import multiprocessing
from contextlib import ExitStack
from pathlib import Path

from audio.engine import create_audio_engine
from protocol.windows_pipe import LocalStopSignal
from utils.hotcues import HotCueStore
from utils.logging_setup import configure_logging

from .controller_runtime import ControllerRuntime
from .ipc import BackendServer
from .service import BackendService


def main():
    parser = argparse.ArgumentParser(description="Host local PILLDJ sin Qt")
    parser.add_argument("--endpoint")
    parser.add_argument(
        "--no-audio", action="store_true", help="Diagnóstico: no abrir salida física"
    )
    parser.add_argument(
        "--no-midi", action="store_true", help="Diagnóstico: no abrir puertos"
    )
    parser.add_argument("--cue-dir", type=Path)
    arguments = parser.parse_args()
    configure_logging()
    logger = logging.getLogger(__name__)
    with ExitStack() as cleanup:
        # La primera instancia reserva propiedad ANTES de crear/abrir audio o MIDI.
        server = BackendServer(endpoint=arguments.endpoint)
        cleanup.callback(server.close)
        stop = cleanup.enter_context(LocalStopSignal(server.endpoint, create=True))
        cues = HotCueStore(arguments.cue_dir) if arguments.cue_dir else HotCueStore()
        cleanup.callback(cues.close)
        engine = create_audio_engine()
        cleanup.callback(engine.stop)
        backend = BackendService(engine, cues)
        backend.host_mode = "standalone"
        cleanup.callback(backend.close)
        controller_runtime = None
        if not arguments.no_midi:
            controller_runtime = ControllerRuntime(backend)
            cleanup.callback(controller_runtime.close)
        # Detener admisión antes de cerrar puertos, servicios y motor.
        cleanup.callback(server.close)
        if not arguments.no_audio:
            engine.start()
            if not engine._running:
                raise RuntimeError(engine.last_error or "No arrancó la salida de audio")
        if not arguments.no_midi:
            controller_runtime.start()
        server.backend = backend
        server.start()
        logger.info("Host local activo: %s", server.endpoint)
        while not stop.wait(server.settings["io_poll_seconds"]):
            if not server.is_alive:
                raise RuntimeError(server.last_error or "El listener terminó")
        logger.info("Parada explícita del host local")


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
