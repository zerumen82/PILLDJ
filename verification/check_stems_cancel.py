"""Verifica cancelación real del proceso externo sin activar el motor."""
import json
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import soundfile as sf
from audio.deck import Deck
from utils.stems import prepare_stems, stems_settings

path = ROOT / 'verification/stems-cancel-input.wav'
data, rate = sf.read(ROOT / 'verification/stems-python_input.wav', dtype='float32')
sf.write(path, data + np.float32(0.000001), rate, subtype='FLOAT')
deck = Deck(rate, 1024)
deck.load(str(path))
cancel = threading.Event()
result = {}

def work():
    try:
        prepare_stems(str(path), deck, cancel)
        result['error'] = 'Terminó sin cancelarse'
    except InterruptedError:
        result['cancelled'] = True
    except Exception as exc:
        result['error'] = str(exc)

thread = threading.Thread(target=work)
started = time.monotonic()
thread.start()
cancel.wait(1.0)
requested = time.monotonic()
cancel.set()
thread.join(timeout=stems_settings()['stop_seconds'] + 3)
result.update(thread_finished=not thread.is_alive(), cancellation_seconds=time.monotonic()-requested, total_seconds=time.monotonic()-started)
result['passed'] = bool(result.get('cancelled') and result['thread_finished'] and not result.get('error'))
(ROOT/'verification/stems-cancel.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result))
raise SystemExit(0 if result['passed'] else 1)
