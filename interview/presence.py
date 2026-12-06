import threading
import time

class Presence:
    """Process-local presence; disconnected entries expire after 30 seconds."""
    def __init__(self, timeout=30, clock=time.monotonic):
        self.timeout, self.clock = timeout, clock
        self._entries = {}
        self._lock = threading.Lock()

    def heartbeat(self, session_id, name):
        with self._lock:
            self._entries[session_id] = (name, self.clock())

    def leave(self, session_id):
        with self._lock:
            self._entries.pop(session_id, None)

    def connected(self):
        with self._lock:
            now = self.clock()
            self._entries = {k: v for k, v in self._entries.items() if now - v[1] < self.timeout}
            return [v[0] for v in self._entries.values()]
