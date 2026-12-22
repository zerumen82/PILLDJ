"""Referencias locales estables y audio compartido; solo fuera del callback.

El pipe es privado entre nuestros dos procesos. Nunca deserializar datos de red
ni archivos externos con este protocolo pickle.
"""

import io
import pickle
import weakref
from collections import deque
from multiprocessing.shared_memory import SharedMemory
from uuid import uuid4

import numpy as np

from .beatgrid import BeatGrid
from .deck import AudioTrack
from .performance import GestureToken
from .stems import StemBank


class ObjectChannel:
    def __init__(self):
        self._references = weakref.WeakValueDictionary()
        self._keys = {}
        self._descriptors = {}
        self._memory = {}
        self._owned = set()
        self._retired = deque()

    def _remember(self, obj, key, descriptor):
        self._references[key] = obj
        self._keys[id(obj)] = (weakref.ref(obj), key)
        self._descriptors[key] = descriptor

    def _reference(self, obj, headers):
        if not isinstance(obj, (AudioTrack, StemBank, GestureToken, BeatGrid)):
            return None
        existing = self._keys.get(id(obj))
        if existing and existing[0]() is obj:
            key = existing[1]
        elif isinstance(obj, GestureToken):
            key = obj.identity
            self._remember(obj, key, ("token",))
        elif isinstance(obj, BeatGrid):
            key = uuid4().hex
            self._remember(obj, key, ("grid", obj.frames, obj.sample_rate))
        else:
            key = uuid4().hex
            samples = obj.data if isinstance(obj, AudioTrack) else obj.samples
            memory = SharedMemory(create=True, size=samples.nbytes)
            self._memory[key] = memory
            self._owned.add(key)
            view = np.ndarray(samples.shape, samples.dtype, buffer=memory.buf)
            np.copyto(view, samples)
            descriptor = (memory.name, samples.shape, samples.dtype.str)
            if isinstance(obj, AudioTrack):
                descriptor = (
                    "track",
                    descriptor,
                    obj.filename,
                    obj.cue_key,
                    obj.hotcues,
                )
            else:
                descriptor = ("stems", descriptor)
            self._remember(obj, key, descriptor)
            weakref.finalize(samples, self._retired.append, key)
        headers[key] = self._descriptors[key]
        return key

    def pack(self, value):
        self.collect()
        headers, buffer = {}, io.BytesIO()
        pickler = pickle.Pickler(buffer, protocol=pickle.HIGHEST_PROTOCOL)
        pickler.persistent_id = lambda obj: self._reference(obj, headers)
        pickler.dump(value)
        return headers, buffer.getvalue()

    def unpack(self, packet):
        headers, payload = packet
        staged = {}
        for key, descriptor in headers.items():
            obj = self._references.get(key)
            if obj is None:
                kind = descriptor[0]
                if kind == "token":
                    obj = GestureToken(key)
                elif kind == "grid":
                    frames = np.asarray(descriptor[1], dtype=np.int64)
                    frames.setflags(write=False)
                    obj = BeatGrid(frames, descriptor[2])
                else:
                    name, shape, dtype = descriptor[1]
                    memory = SharedMemory(name=name)
                    self._memory[key] = memory
                    data = np.ndarray(shape, np.dtype(dtype), buffer=memory.buf)
                    data.setflags(write=False)
                    obj = (
                        AudioTrack(data, *descriptor[2:])
                        if kind == "track"
                        else StemBank(data)
                    )
                    weakref.finalize(data, self._retired.append, key)
                self._remember(obj, key, descriptor)
            staged[key] = obj
        unpickler = pickle.Unpickler(io.BytesIO(payload))
        unpickler.persistent_load = staged.__getitem__
        return unpickler.load()

    def collect(self):
        for _ in range(len(self._retired)):
            key = self._retired.popleft()
            memory = self._memory.pop(key, None)
            if memory is not None:
                memory.close()
                if key in self._owned:
                    memory.unlink()
                    self._owned.discard(key)
        for identity, (reference, key) in tuple(self._keys.items()):
            if reference() is None:
                self._keys.pop(identity, None)
                self._descriptors.pop(key, None)

    def close(self):
        for key, memory in self._memory.items():
            memory.close()
            if key in self._owned:
                memory.unlink()
        self._memory.clear()
        self._owned.clear()
        self._keys.clear()
        self._references.clear()
        self._descriptors.clear()
