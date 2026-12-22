"""Selección canónica sobre el orden real publicado por una vista, sin Qt."""

from .coordinator import coordinated


class NavigationService:
    def __init__(self, backend):
        self.backend = backend
        self.coordinator = None
        self.owner = None
        self.collection = self.mix = ()
        self.collection_selected = self.mix_selected = None
        self.active = "collection"
        self.revision = 0
        self.last_load = None

    @coordinated
    def publish(self, owner: str, collection: list[str], mix: list[str], active: str):
        if not isinstance(owner, str) or not owner or self.owner not in (None, owner):
            raise ValueError("La navegación pertenece a otra vista")
        if active not in ("collection", "mix"):
            raise ValueError("Vista de carga inválida")
        for values in (collection, mix):
            if (
                not isinstance(values, list)
                or any(not isinstance(value, str) or not value for value in values)
                or len(set(values)) != len(values)
            ):
                raise ValueError("Referencias de vista inválidas")
        library = self.backend.library
        if any(library.key(path) not in library.entries for path in collection):
            raise ValueError("La vista contiene una pista no disponible")
        if not set(mix) <= {row["id"] for row in library.mix_rows}:
            raise ValueError("La vista contiene un ID MIX no disponible")
        context = (owner, tuple(collection), tuple(mix), active)
        if context == (self.owner, self.collection, self.mix, self.active):
            return
        self.owner, self.collection, self.mix, self.active = context
        # La publicación no reenvía selección antigua desde una UI pausada.
        if self.collection_selected not in self.collection:
            self.collection_selected = None
        if self.mix_selected not in self.mix:
            self.mix_selected = None
        self.revision += 1

    @coordinated
    def select(self, owner: str, scope: str, key: str | None):
        if self.owner != owner or scope not in ("collection", "mix"):
            raise ValueError("Selección sin una vista propietaria válida")
        values = getattr(self, scope)
        if key is not None and (not isinstance(key, str) or key not in values):
            raise ValueError("La selección no pertenece a la vista")
        if getattr(self, scope + "_selected") != key:
            setattr(self, scope + "_selected", key)
            self.revision += 1

    @coordinated
    def browse(self, delta: int):
        if type(delta) is not int:
            raise ValueError("Paso de navegación inválido")
        if not self.collection:
            return
        index = (
            self.collection.index(self.collection_selected)
            if self.collection_selected in self.collection
            else -1
        )
        self.select(
            self.owner,
            "collection",
            self.collection[max(0, min(len(self.collection) - 1, index + delta))],
        )

    @coordinated
    def load_selected(self, deck: str):
        if deck not in self.backend.decks:
            raise ValueError("Deck de carga no válido")
        key = getattr(self, self.active + "_selected")
        if key is None:
            return None
        library = self.backend.library
        if self.active == "mix":
            path = next(
                (row["path"] for row in library.mix_rows if row["id"] == key), None
            )
            if path is None:
                raise ValueError("La fila seleccionada ya no está en MIX")
        else:
            entry = library.entries.get(library.key(key))
            if entry is None:
                raise ValueError("La pista seleccionada ya no está disponible")
            path = entry.path
        generation = self.backend.decks[deck].load(path)
        self.last_load = dict(deck=deck, path=path, generation=generation)
        self.revision += 1
        return dict(self.last_load)

    @coordinated
    def release_owner(self, owner: str):
        if self.owner == owner:
            self.owner = None
            self.collection = self.mix = ()
            self.collection_selected = self.mix_selected = None
            self.revision += 1

    @coordinated(allow_closed=True)
    def snapshot(self):
        return dict(
            owner=self.owner,
            revision=self.revision,
            active=self.active,
            collection_count=len(self.collection),
            mix_count=len(self.mix),
            collection_selected=self.collection_selected,
            mix_selected=self.mix_selected,
            last_load=dict(self.last_load) if self.last_load is not None else None,
        )
