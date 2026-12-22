"""Actor de QA separado: stdin orquesta; las órdenes reales viajan por named pipe."""

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from protocol.client import BackendClient


def main():
    with BackendClient(sys.argv[1], session_id="native-ipc-qa") as client:
        print(
            json.dumps({"pid": os.getpid(), "server_pid": client.server_pid}),
            flush=True,
        )
        for line in sys.stdin:
            message = json.loads(line)
            exit_after = message.pop("qa_exit_after", False)
            began = time.perf_counter()
            if message.pop("qa_gesture_probe", False):
                scope = message["scope"]
                begun = client.request("performance", operation="jog_begin", **scope)
                token = begun["payload"]["gesture_id"]
                client.request(
                    "performance",
                    operation="jog_move",
                    turns=0.002,
                    gesture_id=token,
                    **scope,
                )
                time.sleep(0.04)
                held = client.request("get_state")
                client.request(
                    "performance",
                    operation="jog_release",
                    deck=scope["deck"],
                    gesture_id=token,
                )
                time.sleep(0.04)
                released = client.request("get_state")
                reply = {"held": held, "released": released}
            elif message.pop("qa_library_probe", False):
                before = client.request("get_state")
                page = client.request("library_query", scope="mix")["payload"]
                last = page["rows"][-1]["id"]
                moved = client.request(
                    "library",
                    operation="mix_move",
                    ids=[last],
                    destination=0,
                    mix_revision=page["mix_revision"],
                )
                restored = client.request(
                    "library",
                    operation="mix_move",
                    ids=[last],
                    destination=page["total"],
                    mix_revision=moved["payload"]["mix_revision"],
                )
                deadline = time.perf_counter() + client.timeout
                while True:
                    saved = client.request("get_state")["payload"]["library"]
                    if (
                        saved["saved_mix_revision"]
                        == restored["payload"]["mix_revision"]
                        or time.perf_counter() >= deadline
                    ):
                        break
                    time.sleep(0.01)
                changed = client.request(
                    "set_control", deck="B", control="gain", value=0.65
                )
                time.sleep(0.1)  # Solo QA: observar callbacks sin procesar eventos Qt.
                after = client.request("get_state")
                reply = dict(
                    before=before,
                    changed=changed,
                    after=after,
                    moved=moved,
                    restored=restored,
                    saved=saved,
                )
            elif message.pop("qa_block_probe", False):
                before = client.request("get_state")
                changed = client.request(
                    "set_control", deck="B", control="gain", value=0.65
                )
                time.sleep(
                    0.1
                )  # Solo QA: observar avance mientras el hilo Qt no atiende eventos.
                after = client.request("get_state")
                reply = {"before": before, "changed": changed, "after": after}
            else:
                reply = client.request(**message)
            print(
                json.dumps(
                    {
                        "reply": reply,
                        "completed_qpc": time.perf_counter(),
                        "elapsed_seconds": time.perf_counter() - began,
                    }
                ),
                flush=True,
            )
            if exit_after:
                os._exit(0)  # Solo QA: simular muerte sin cierre limpio de la conexión.


if __name__ == "__main__":
    main()
