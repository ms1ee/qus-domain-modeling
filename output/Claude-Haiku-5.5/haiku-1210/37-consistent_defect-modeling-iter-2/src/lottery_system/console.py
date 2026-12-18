"""Thread-based input channel so that commands can be read while the lottery runs."""
from __future__ import annotations

import queue
import sys
import threading

_EOF = object()


class InputChannel:
    """Reads stdin in a background thread and exposes queued lines.

    Allows the lottery loop to poll for commands (pause/continue/terminate)
    without blocking, while normal prompts can block until a line arrives.
    """

    def __init__(self, stream=None) -> None:
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._eof = False

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._reader, name="input-reader", daemon=True)
            self._thread.start()

    def _reader(self) -> None:
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            if not line:
                self._queue.put(_EOF)
                return
            self._queue.put(line.rstrip("\r\n"))

    def _unwrap(self, item):
        if item is _EOF:
            self._eof = True
            raise EOFError("input stream closed")
        return item

    def prompt(self, text: str = "") -> str:
        """Print an optional prompt and block until a line is available."""
        if text:
            print(text, end="", flush=True)
        if self._eof:
            raise EOFError("input stream closed")
        return self._unwrap(self._queue.get())

    def poll(self) -> str | None:
        """Return the next queued line without blocking, or None if none is waiting."""
        if self._eof:
            raise EOFError("input stream closed")
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        return self._unwrap(item)
