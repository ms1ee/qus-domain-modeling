"""Background stdin reader allowing non-blocking command detection during lottery rounds."""

from __future__ import annotations

import queue
import sys
import threading


class InputReader:
    """Reads lines from stdin in a daemon thread and exposes them through a queue."""

    def __init__(self, stream=None) -> None:
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue[str] = queue.Queue()
        self._closed = False
        self._started = False
        self._thread = threading.Thread(
            target=self._reader_loop, name="stdin-reader", daemon=True
        )

    def start(self) -> None:
        if not self._started:
            self._started = True
            self._thread.start()

    def _reader_loop(self) -> None:
        try:
            while True:
                line = self._stream.readline()
                if line == "":
                    break
                self._queue.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        finally:
            self._closed = True

    @property
    def closed(self) -> bool:
        """True when input has ended and no pending lines remain."""
        return self._closed and self._queue.empty()

    def get_line(self, prompt: str = "") -> str | None:
        """Blocking read of one line. Returns None when input has ended."""
        if prompt:
            print(prompt, end="", flush=True)
        while True:
            try:
                return self._queue.get(timeout=0.1)
            except queue.Empty:
                if self._closed and self._queue.empty():
                    return None

    def poll(self, timeout: float) -> str | None:
        """Wait up to ``timeout`` seconds for a line. Returns None on timeout."""
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None
