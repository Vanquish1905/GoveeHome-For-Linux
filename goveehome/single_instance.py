"""One running copy per user on Windows and macOS.

On Linux GApplication does this through D-Bus. Windows and macOS have no
session bus, so a second start would run a second copy next to one that was
started with the computer: two programs on the lights' port, and a window
that never appears. Instead the first copy listens on a local port; a second
start tells it to show its window and quits.
"""

from __future__ import annotations

import getpass
import logging
import socket
import threading
import zlib
from collections.abc import Callable

log = logging.getLogger(__name__)

MESSAGE = b"goveehome:show\n"


def port() -> int:
    """A port of its own for every user of the computer."""
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    return 47000 + zlib.crc32(user.encode()) % 2000


def ask_running_copy() -> bool:
    """True when another copy is running and was asked to show its window."""
    try:
        with socket.create_connection(("127.0.0.1", port()), timeout=0.7) as conn:
            conn.sendall(MESSAGE)
            conn.settimeout(1.5)
            return conn.recv(16).startswith(b"ok")
    except OSError:
        return False


class Listener:
    def __init__(self, on_show: Callable[[], None]):
        self.on_show = on_show
        self._sock: socket.socket | None = None

    def start(self) -> bool:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(("127.0.0.1", port()))
            sock.listen(4)
        except OSError as exc:
            log.warning("single instance port busy: %s", exc)
            sock.close()
            return False
        self._sock = sock
        threading.Thread(target=self._loop, name="single-instance", daemon=True).start()
        return True

    def _loop(self) -> None:
        while self._sock is not None:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            with conn:
                try:
                    conn.settimeout(1.0)
                    if conn.recv(64).startswith(MESSAGE.strip()):
                        conn.sendall(b"ok\n")
                        self.on_show()
                except OSError:
                    pass

    def stop(self) -> None:
        sock, self._sock = self._sock, None
        if sock is not None:
            sock.close()
