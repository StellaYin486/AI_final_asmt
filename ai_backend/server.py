"""Line protocol over loopback. One active focus round per local game instance."""
from dataclasses import dataclass
import re
import select
import socket
import threading
import time

PORT = 47653
HOLD = 0.20
MAX_GAP = 0.120
DEADLINE = 4.0


@dataclass
class _Round:
    started: float
    start_hand: float = 0.0
    last: float = 0.0
    count: int = 0
    done: bool = False


class FocusServer:
    def __init__(self, port=PORT):
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self._listener.bind(("127.0.0.1", port))
            self._listener.listen(2)
        except BaseException:
            self._listener.close()
            raise
        self._listener.settimeout(.10)
        self.port = self._listener.getsockname()[1]
        self._lock = threading.Lock()
        self._round = None
        self._failed = threading.Event()
        self._stop = threading.Event()
        self._worker = threading.Thread(target=self._serve, name="focus-loopback", daemon=True)
        self.rounds = self.hits = 0

    def __enter__(self):
        self._worker.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._worker.join(1.2)
        self._listener.close()

    def fail(self):
        self._failed.set()

    def _active(self, now):
        """Called with the lock held. A completed or expiring socket is not a request."""
        r = self._round
        return (r is not None and not r.done and not self._failed.is_set()
                and not self._stop.is_set() and now - r.started < DEADLINE)

    def accepts_frame(self, captured):
        with self._lock:
            now = time.monotonic()
            r = self._round
            return (self._active(now) and r.started <= captured <= now
                    and r.last < captured and now - captured <= MAX_GAP)

    def observe(self, present, captured=None):
        """One observation per fresh frame. Camera and network share a monotonic clock."""
        now = time.monotonic()
        stamp = now if captured is None else captured
        with self._lock:
            r = self._round
            if not self._active(now) or stamp < r.started or stamp <= r.last:
                return
            if not present or now - stamp > MAX_GAP or stamp > now or stamp - r.last > MAX_GAP:
                r.count = 0
            r.last = stamp
            if not present or now - stamp > MAX_GAP or stamp > now:
                return
            if r.count == 0:
                r.start_hand = stamp
            r.count += 1
            r.done = r.count >= 4 and stamp - r.start_hand >= HOLD

    def state(self):
        with self._lock:
            r = self._round
            if not r or self._failed.is_set() or time.monotonic() - r.started >= DEADLINE:
                return 'IDLE', 0.0
            if r.done:
                return 'HAND', 1.0
            if not r.count or time.monotonic() - r.last > MAX_GAP:
                return 'READY', 0.0
            return 'HOLD', min((r.last - r.start_hand) / HOLD, 1.0)

    def _serve(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._listener.accept()
                with conn:
                    conn.settimeout(.35)
                    self._session(conn)
            except OSError:
                pass
            finally:
                with self._lock:
                    self._round = None

    def _session(self, conn):
        buf = bytearray()
        limit = time.monotonic() + .40
        while b'\n' not in buf and len(buf) < 64 and time.monotonic() < limit:
            block = conn.recv(64 - len(buf))
            if not block:
                return
            buf.extend(block)
        result = re.fullmatch(rb'FOCUS/1 ([0-9a-f]{32})\r?\n', buf)
        if not result:
            return
        suffix = b' ' + result[1] + b'\n'
        if self._failed.is_set():
            conn.sendall(b'ERROR' + suffix)
            return
        with self._lock:
            self.rounds += 1
            r = self._round = _Round(time.monotonic())
            conn.sendall(b'READY' + suffix)
        print("READY round", self.rounds, flush=True)
        while time.monotonic() - r.started < DEADLINE:
            if self._failed.is_set():
                conn.sendall(b'ERROR' + suffix)
                return
            if self._stop.is_set():
                return
            if select.select([conn], [], [], .005)[0]:
                # A disconnect or additional command ends this one-shot session.
                return
            with self._lock:
                done = r.done
            if done:
                if time.monotonic() - r.started < DEADLINE:
                    conn.sendall(b'HAND' + suffix)
                    self.hits += 1
                    print(f"HAND round {self.rounds}, {1000*(time.monotonic()-r.started):.0f} ms", flush=True)
                return
        # The game also expires its request at 4 s, on the next input update.
        # No results are accepted here. Let its socket close first so that a
        # normal timeout doesn't appear to tML as a lost connection.
        select.select([conn], [], [], .15)
