import argparse
import logging
import multiprocessing
import sys
from contextlib import ExitStack


def main() -> None:
    # Windows spawn reimporta main: no cargar Qt/controladoras en los hijos DSP.
    from PyQt6.QtWidgets import QApplication

    from audio.engine import create_audio_engine
    from backend.controller import ControllerBridge
    from backend.ipc import BackendServer
    from controllers.manager import ControllerManager
    from ui.layout import LayoutManager
    from ui.main_window import MainWindow
    from utils.config import get_config
    from utils.identity import APP_NAME, APP_VERSION, configure_windows_identity
    from utils.logging_setup import configure_logging
    from utils.migration import migrate_legacy_data

    parser = argparse.ArgumentParser(description=APP_NAME)
    verification = parser.add_mutually_exclusive_group()
    verification.add_argument(
        "--verify",
        metavar="REPORT.json",
        help="Verificar UI/audio reales y guardar evidencia local",
    )
    verification.add_argument(
        "--verify-stems",
        metavar="REPORT.json",
        help="Verificar además separación local y EQ por fuentes reales",
    )
    verification.add_argument(
        "--verify-fx",
        metavar="REPORT.json",
        help="Verificar botonera FX y SYNC de dos decks",
    )
    verification.add_argument(
        "--verify-performance",
        metavar="REPORT.json",
        help="Verificar ocho FX asignables y transporte jog/Slip con audio real",
    )
    verification.add_argument(
        "--verify-controller",
        metavar="REPORT.json",
        help="Prueba física guiada de los cuatro botones FX de la Inpulse 500",
    )
    verification.add_argument(
        "--verify-banks",
        metavar="REPORT.json",
        help="Verificar Hot Cue/Loop/Slicer/Sampler y carpetas con salida real",
    )
    arguments = parser.parse_args()
    verification_report = (
        arguments.verify
        or arguments.verify_stems
        or arguments.verify_fx
        or arguments.verify_performance
        or arguments.verify_banks
        or arguments.verify_controller
    )
    migration_report = migrate_legacy_data()
    log_path = configure_logging()
    logger = logging.getLogger(__name__)
    logger.info("Inicio de %s; registro=%s", APP_NAME, log_path)
    logger.info("Migración de datos: %s", migration_report)
    if not configure_windows_identity():
        logger.warning("No se pudo fijar la identidad de barra de tareas Windows")
    app = QApplication([sys.argv[0]])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_NAME)
    with ExitStack() as cleanup:
        server = None
        if get_config()["backend"]["ipc"]["enabled"] and not verification_report:
            server = BackendServer()
            cleanup.callback(server.close)
        engine = create_audio_engine()
        cleanup.callback(engine.stop)
        window = MainWindow(engine)
        cleanup.callback(window.close_workers)
        layout = LayoutManager()
        logger.info("Ajustes migrados: %s", layout.migrated_count)
        if not verification_report:
            layout.restore(window)
        controllers = ControllerManager(
            ControllerBridge(window.backend, window.controller_action.emit)
        )
        cleanup.callback(controllers.shutdown)
        if server is not None:
            cleanup.callback(server.close)
            server.backend = window.backend
            server.start()
        window.controller_feedback.connect(controllers.update_feedback)
        try:
            if not verification_report or arguments.verify_controller:
                controllers.discover()
            window.showMaximized()
            # Materiales y fuentes nativos se preparan antes de abrir el stream.
            app.processEvents()
            if not arguments.verify_banks:
                engine.start()
            if verification_report:
                if arguments.verify_banks:
                    from utils.verification_banks import start_verification

                    start_verification(app, engine, window, verification_report)
                elif arguments.verify_controller:
                    from utils.verification_controller import start_verification

                    start_verification(
                        app, engine, window, controllers, verification_report
                    )
                elif arguments.verify_fx or arguments.verify_performance:
                    from utils.verification_fx import start_verification

                    start_verification(
                        app,
                        engine,
                        window,
                        verification_report,
                        bool(arguments.verify_performance),
                    )
                else:
                    from utils.verification import start_verification

                    start_verification(
                        app,
                        engine,
                        window,
                        verification_report,
                        bool(arguments.verify_stems),
                    )
            exit_code = app.exec()
        finally:
            if not verification_report:
                layout.save(window)
            logger.info("Cierre de %s", APP_NAME)
    sys.exit(exit_code)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        main()
    except Exception:
        logging.getLogger(__name__).exception("Error de inicio o cierre")
        sys.exit(1)
