"""Reglas del rack central; el coordinador posee selección, cantidades y gestos."""

import math
from uuid import uuid4

from utils.config import get_config

from .coordinator import coordinated


class FxService:
    def __init__(self, engine):
        self.engine = engine
        self.decks = {"A": engine.deck_a, "B": engine.deck_b}
        self.settings = get_config()["effects"]["launcher"]
        self.assignments = list(self.settings["assignments"])
        self.mode = self.settings["mode"]
        self.selected = frozenset()
        self.amounts = {name: 0.5 for name in self.decks}
        self._held = {}
        self.closed = False
        self.coordinator = None
        self._apply()

    def _notify(self):
        notify = getattr(self.engine, "notify_controls", None)
        if notify is not None:
            notify()

    def _slot(self, slot):
        if type(slot) is not int or slot not in range(len(self.assignments)):
            raise ValueError("Botón FX fuera de rango")

    def _deck(self, name):
        if name not in self.decks:
            raise ValueError("Deck FX no válido")
        return self.decks[name]

    @coordinated
    def set_filter(self, deck_name: str, value: float) -> str:
        deck = self._deck(deck_name)
        if (
            type(value) not in (int, float)
            or not math.isfinite(value)
            or not 0 <= value <= 1
        ):
            raise ValueError("Cantidad de filtro inválida")
        settings = get_config()["effects"]
        low, high = settings["hpf_hz"], min(settings["lpf_hz"], deck.sample_rate / 2)
        chain = deck.effects
        if value < 0.5:
            chain.set_fx_active("lpf", True)
            chain.set_fx_active("hpf", False)
            chain.hpf.set_cutoff(low)
            cutoff = low * (high / low) ** (value * 2)
            chain.lpf.set_cutoff(cutoff)
            label = f"LPF {cutoff:.0f} Hz"
        else:
            chain.set_fx_active("lpf", False)
            chain.set_fx_active("hpf", value > 0.5)
            chain.lpf.set_cutoff(high)
            cutoff = low * (high / low) ** ((value - 0.5) * 2)
            chain.hpf.set_cutoff(cutoff)
            label = f"HPF {cutoff:.0f} Hz"
        self._notify()
        return label

    def _apply(self, deck_name=None):
        for name, deck in self.decks.items():
            if deck_name is not None and name != deck_name:
                continue
            chain = deck.effects
            chain.bypass = False
            if self.selected:
                for effect in self.selected:
                    cutoff = self.settings["filter_cutoff"].get(effect)
                    if cutoff is not None and getattr(chain, effect).cutoff != cutoff:
                        getattr(chain, effect).set_cutoff(cutoff)
                chain.configure_fx(self.selected, abs(self.amounts[name] - 0.5) * 2)
            else:
                chain.all_fx_off()
                chain.set_fx_depth(1.0)
                self.set_filter(name, self.amounts[name])
        self._notify()

    @coordinated
    def set_amount(self, deck_name: str, value: float) -> None:
        self._deck(deck_name)
        if (
            type(value) not in (int, float)
            or not math.isfinite(value)
            or not 0 <= value <= 1
        ):
            raise ValueError("Cantidad FX inválida")
        self.amounts[deck_name] = float(value)
        self._apply(deck_name)

    @coordinated
    def set_selected(self, effect: str, enabled: bool) -> None:
        if effect not in self.assignments or type(enabled) is not bool:
            raise ValueError("Selección FX inválida")
        self.selected = (
            self.selected | {effect} if enabled else self.selected - {effect}
        )
        self._apply()

    @coordinated
    def set_mode(self, mode: str) -> None:
        if mode not in ("hold", "toggle"):
            raise ValueError("Modo FX inválido")
        if mode != self.mode:
            self.mode = mode
            self.all_off()

    @coordinated
    def all_off(self) -> None:
        self._held.clear()
        self.selected = frozenset()
        self.amounts = {name: 0.5 for name in self.decks}
        self._apply()

    @coordinated
    def assign_effect(self, slot: int, effect: str) -> None:
        self._slot(slot)
        if effect not in self.settings["catalog"]:
            raise ValueError("Asignación FX inválida")
        if self.assignments[slot] == effect:
            return
        self.all_off()
        assignments = list(self.assignments)
        if effect in assignments:
            previous = assignments.index(effect)
            assignments[previous] = assignments[slot]
        assignments[slot] = effect
        self.assignments = assignments

    @coordinated
    def restore_assignments(self, assignments) -> None:
        if (
            not isinstance(assignments, (list, tuple))
            or len(assignments) != len(self.assignments)
            or any(
                not isinstance(name, str) or name not in self.settings["catalog"]
                for name in assignments
            )
            or len(set(assignments)) != len(assignments)
        ):
            raise ValueError("Banco FX guardado incompatible")
        self.all_off()
        self.assignments = list(assignments)

    @coordinated
    def button(self, slot: int, pressed: bool, owner: str, gesture_id=None):
        self._slot(slot)
        if type(pressed) is not bool or not isinstance(owner, str) or not owner:
            raise ValueError("Gesto FX inválido")
        if self.mode == "toggle":
            if pressed:
                effect = self.assignments[slot]
                self.set_selected(effect, effect not in self.selected)
            return None
        key = (owner, slot)
        previous = self._held.get(key)
        if (
            not pressed
            and gesture_id is not None
            and (previous is None or gesture_id != previous[0])
        ):
            return None
        if previous is not None:
            del self._held[key]
        if pressed:
            gesture_id = uuid4().hex
            self._held[key] = (gesture_id, self.assignments[slot])
        self.selected = frozenset(effect for _, effect in self._held.values())
        self._apply()
        return gesture_id if pressed else None

    @coordinated
    def release_owner(self, owner: str | None = None):
        keys = [key for key in self._held if owner is None or key[0] == owner]
        if not keys:
            return
        for key in keys:
            del self._held[key]
        self.selected = frozenset(effect for _, effect in self._held.values())
        self._apply()

    @coordinated
    def set_bypass(self, name: str, enabled: bool):
        if type(enabled) is not bool:
            raise ValueError("Bypass inválido")
        self._deck(name).effects.bypass = enabled
        self._notify()

    @coordinated(allow_closed=True)
    def snapshot(self):
        return dict(
            assignments=list(self.assignments),
            selected=sorted(self.selected),
            mode=self.mode,
            amounts=dict(self.amounts),
            bypass={name: deck.effects.bypass for name, deck in self.decks.items()},
        )

    @coordinated(allow_closed=True)
    def close(self):
        if not self.closed:
            self.release_owner()
            self.closed = True
