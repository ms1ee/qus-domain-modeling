"""Background stdin reader so control commands can be received during a draw."""

from __future__ import annotations

import sys
import threading
from collections import deque

CONTROL_COMMANDS = ("pause", "continue", "terminate")


class InputClosed(Exception):
    """Raised when standard input has been closed."""


class InputReader:
    """Reads lines from a stream in a daemon thread and buffers them."""

    def __init__(self, stream=None) -> None:
        self._stream = stream if stream is not None else sys.stdin
        self._buffer: deque[str] = deque()
        self._condition = threading.Condition()
        self._closed = False
        self._thread = threading.Thread(target=self._reader_loop, name="stdin-reader", daemon=True)
        self._thread.start()

    def _reader_loop(self) -> None:
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            with self._condition:
                if not line:
                    self._closed = True
                    self._condition.notify_all()
                    return
                self._buffer.append(line.strip())
                self._condition.notify_all()

    def get_line(self, prompt: str = "") -> str | None:
        """Print the prompt and block until a line is available. None when input is closed."""
        print(prompt, end="", flush=True)
        with self._condition:
            while not self._buffer and not self._closed:
                self._condition.wait()
            if self._buffer:
                return self._buffer.popleft()
            return None

    def take_control_command(self, allowed: tuple[str, ...] = CONTROL_COMMANDS) -> str | None:
        """Non-blocking: remove and return the first buffered control command, if any."""
        with self._condition:
            return self._pop_matching(allowed)

    def wait_for_command(self, allowed: tuple[str, ...]) -> str | None:
        """Blocking: wait for one of the allowed commands. None if input is closed."""
        with self._condition:
            while True:
                command = self._pop_matching(allowed)
                if command is not None:
                    return command
                if self._closed:
                    return None
                self._condition.wait()

    def _pop_matching(self, allowed: tuple[str, ...]) -> str | None:
        for index, item in enumerate(self._buffer):
            if item.lower() in allowed:
                del self._buffer[index]
                return item.lower()
        return None
