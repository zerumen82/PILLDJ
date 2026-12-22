"""Cola real de control: orden, propietario, cierre y backpressure explícitos."""

import threading
import time
import unittest

from backend.coordinator import Coordinator, CoordinatorClosed, CoordinatorFull


class CoordinatorTests(unittest.TestCase):
    def make_coordinator(self, **values):
        coordinator = Coordinator(**values)
        self.addCleanup(coordinator.close)
        return coordinator

    def test_fifo_and_nested_calls_execute_in_one_control_thread(self):
        coordinator = self.make_coordinator()
        found = []
        futures = [
            coordinator.submit(lambda i=i: found.append((i, threading.get_ident())))
            for i in range(10)
        ]
        for future in futures:
            future.result(timeout=2)
        self.assertEqual([i for i, _ in found], list(range(10)))
        self.assertEqual({owner for _, owner in found}, {coordinator.thread_id})
        self.assertNotEqual(coordinator.thread_id, threading.get_ident())
        self.assertEqual(coordinator.call(lambda: coordinator.call(lambda: 42)), 42)

    def test_full_queue_is_rejected_without_silent_loss(self):
        coordinator = self.make_coordinator(queue_size=2)
        started, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        running = coordinator.submit(lambda: (started.set(), release.wait(timeout=2)))
        self.assertTrue(started.wait(timeout=1))
        first = coordinator.submit(lambda: 1)
        second = coordinator.submit(lambda: 2)
        with self.assertRaises(CoordinatorFull):
            coordinator.submit(lambda: 3)
        release.set()
        running.result(timeout=2)
        self.assertEqual((first.result(timeout=2), second.result(timeout=2)), (1, 2))

    def test_pending_timed_out_call_is_cancelled(self):
        coordinator = self.make_coordinator(call_timeout_seconds=0.02)
        started, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        coordinator.submit(lambda: (started.set(), release.wait(timeout=2)))
        self.assertTrue(started.wait(timeout=1))
        found = []
        with self.assertRaises(TimeoutError):
            coordinator.call(lambda: found.append(True))
        release.set()
        time.sleep(0.04)
        self.assertEqual(coordinator.call(lambda: len(found)), 0)

    def test_tick_runs_without_any_qt_event_loop(self):
        ticked = threading.Event()
        coordinator = self.make_coordinator(tick=ticked.set)
        self.assertTrue(ticked.wait(timeout=1))
        coordinator.close()
        self.assertFalse(coordinator.is_alive)

    def test_shutdown_finalizer_uses_owner_and_rejects_later_work(self):
        coordinator = self.make_coordinator()
        owners = []
        coordinator.close(lambda: owners.append(threading.get_ident()))
        self.assertEqual(owners, [coordinator.thread_id])
        self.assertFalse(coordinator.is_alive)
        with self.assertRaises(CoordinatorClosed):
            coordinator.call(lambda: 1)

    def test_command_error_reaches_caller_without_killing_owner(self):
        coordinator = self.make_coordinator()

        def fail():
            raise ValueError("real failure")

        with self.assertRaisesRegex(ValueError, "real failure"):
            coordinator.call(fail)
        self.assertEqual(coordinator.call(lambda: 4), 4)


if __name__ == "__main__":
    unittest.main()
