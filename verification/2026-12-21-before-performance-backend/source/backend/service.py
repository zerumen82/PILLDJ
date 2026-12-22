"""Propietario común de servicios compartidos por las vistas de la consola."""

from audio.engine import AudioEngine
from utils.config import get_config
from utils.hotcues import HotCueStore

from .controller import ControllerRouter
from .coordinator import Coordinator, coordinated
from .deck_service import DeckService


class BackendService:
    def __init__(self, engine: AudioEngine, cue_store: HotCueStore | None = None):
        self.engine = engine
        self.settings = get_config()["backend"]
        self.cue_store = cue_store if cue_store is not None else HotCueStore()
        peers = (engine.deck_a, engine.deck_b)
        self.decks = {
            name: DeckService(deck, name, self.cue_store, peers)
            for name, deck in zip(("A", "B"), peers, strict=True)
        }
        self.closed = False
        self.controller_router = ControllerRouter(self)
        self.coordinator = Coordinator(self._tick)
        self.controller_router.coordinator = self.coordinator
        for service in self.decks.values():
            service.coordinator = self.coordinator

    def _tick(self) -> None:
        if self.closed:
            return
        for service in self.decks.values():
            if not service.closed:
                service._consume_results()
        self.collect_hotcues()

    @coordinated(allow_closed=True)
    def snapshot(self) -> dict:
        return {
            "closed": self.closed,
            "audio": {
                "running": bool(self.engine._running),
                "sample_rate": self.engine.sample_rate,
                "block_size": self.engine.block_size,
                "last_error": self.engine.last_error,
            },
            "decks": {name: service.snapshot() for name, service in self.decks.items()},
        }

    @coordinated(allow_closed=True)
    def collect_hotcues(self) -> None:
        if self.closed:
            return
        for deck in (self.engine.deck_a, self.engine.deck_b):
            self.cue_store.collect(deck)

    def close(self) -> None:
        self.coordinator.close(self._close_owned)

    def _close_owned(self) -> None:
        if self.closed:
            return
        self.engine.stop()
        for service in self.decks.values():
            service.close()
        self.collect_hotcues()
        self.cue_store.close()
        self.closed = True
