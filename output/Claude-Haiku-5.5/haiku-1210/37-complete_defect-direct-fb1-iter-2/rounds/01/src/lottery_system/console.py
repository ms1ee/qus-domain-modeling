"""Thread-based console input.

A single background thread reads stdin and feeds a queue. This lets the main
menu block on input while the lottery loop can poll for control commands
(pause / continue / terminate) without blocking the drawing progress.
"""

import queue
import sys
import threading


class InputHub:
    _EOF = object()

    def __init__(self, stream=None):
        self._stream = stream if stream is not None else sys.stdin
        self._lines = queue.Queue()
        thread = threading.Thread(target=self._pump, name="stdin-reader", daemon=True)
        thread.start()

    def _pump(self):
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            if not line:
                self._lines.put(self._EOF)
                return
            self._lines.put(line.rstrip("\r\n"))

    def _take(self, timeout):
        try:
            item = self._lines.get(timeout=timeout)
        except queue.Empty:
            return None
        if item is self._EOF:
            self._lines.put(self._EOF)  # keep EOF visible to later calls
            raise EOFError("Input stream closed.")
        return item.strip()

    def ask(self, prompt=""):
        """Print prompt and block until a full line is entered."""
        print(prompt, end="", flush=True)
        return self._take(None)

    def poll(self, timeout):
        """Return the next line within timeout seconds, or None if nothing arrived."""
        return self._take(timeout)
