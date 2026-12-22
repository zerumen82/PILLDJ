"""Propietario común de servicios compartidos por las vistas de la consola."""

import threading
from queue import Empty, SimpleQueue

from audio.engine import AudioEngine
from utils.config import get_config
from utils.hotcues import HotCueStore

from .controller import ControllerRouter
from .coordinator import Coordinator, coordinated
from .deck_service import DeckService
from .fx_service import FxService
from .library_service import LibraryService
from .navigation import NavigationService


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
        self._owner_releases = SimpleQueue()
        self.fx = FxService(engine)
        self.library = None
        self.navigation = NavigationService(self)
        self.controller_runtime = None
        self._feedback_state = {}
        self.controller_router = ControllerRouter(self)
        self.coordinator = Coordinator(self._tick)
        self.library = LibraryService(coordinator=self.coordinator)
        self.navigation.coordinator = self.coordinator
        self.controller_router.coordinator = self.coordinator
        self.fx.coordinator = self.coordinator
        for service in self.decks.values():
            service.coordinator = self.coordinator
            service.fx = self.fx
            service.library = self.library
            service.performance.coordinator = self.coordinator

    def _tick(self) -> None:
        if self.closed:
            return
        while True:
            try:
                owner, completed = self._owner_releases.get_nowait()
            except Empty:
                break
            self.release_owner(owner)
            completed.set()
        for service in self.decks.values():
            if not service.closed:
                service._consume_results()
                service.performance.tick()
        self.collect_hotcues()
        if self.library is not None:
            self.library.tick()
            self._feedback_state = self.controller_state()

    @coordinated(allow_closed=True)
    def controller_state(self) -> dict:
        state = {}
        for name, service in self.decks.items():
            deck = service.deck
            state[f"play_{name}"] = bool(deck.playing)
            state[f"sync_{name}"] = deck.sync_status in ("phase", "tempo")
            state[f"vinyl_{name}"] = service.performance.vinyl
            state[f"slip_{name}"] = service.performance.slip
            for slot, point in enumerate(deck.hotcues):
                state[f"pad_{name}_{slot}"] = point is not None
        for slot, effect in enumerate(self.fx.assignments):
            state[f"fx_{slot}"] = effect in self.fx.selected
        return state

    def feedback_snapshot(self) -> dict:
        # El coordinador reemplaza el dict completo; el consumidor nunca espera
        # la cola ni hace I/O MIDI en el hilo de control o callback DSP.
        return dict(self._feedback_state)

    def request_owner_release(self, owner):
        # Canal de lifecycle: no se pierde ante saturación de órdenes ordinarias.
        completed = threading.Event()
        self._owner_releases.put((owner, completed))
        return completed

    @coordinated
    def release_owner(self, owner):
        self.navigation.release_owner(owner)
        self.fx.release_owner(owner)
        for service in self.decks.values():
            service.performance.release_owner(owner)

    @coordinated(allow_closed=True)
    def snapshot(self) -> dict:
        library = self.library.snapshot()
        # Los IDs completos pertenecen a la consulta paginada, no a cada snapshot.
        library.pop("saved_mix_ids")
        return {
            "closed": self.closed,
            "fx": self.fx.snapshot(),
            "library": library,
            "navigation": self.navigation.snapshot(),
            "controllers": self.controller_runtime.status()
            if self.controller_runtime is not None
            else None,
            "audio": {
                "running": bool(self.engine._running),
                "sample_rate": self.engine.sample_rate,
                "block_size": self.engine.block_size,
                "last_error": self.engine.last_error,
            },
            "mixer": {"crossfade": self.engine.mixer.get_crossfade()},
            "decks": {name: service.snapshot() for name, service in self.decks.items()},
        }

    @coordinated(allow_closed=True)
    def collect_hotcues(self) -> None:
        if self.closed:
            return
        for deck in (self.engine.deck_a, self.engine.deck_b):
            self.cue_store.collect(deck)

    def close(self) -> None:
        try:
            if self.controller_runtime is not None:
                self.controller_runtime.close()
        finally:
            self.coordinator.close(self._close_owned)

    def _close_owned(self) -> None:
        if self.closed:
            return
        self.fx.close()
        self.engine.stop()
        for service in self.decks.values():
            service.close()
        try:
            self.library.close()
        finally:
            self.collect_hotcues()
            try:
                self.cue_store.close()
            finally:
                self.closed = True
