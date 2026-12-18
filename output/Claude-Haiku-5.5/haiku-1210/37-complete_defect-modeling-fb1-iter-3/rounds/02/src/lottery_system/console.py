"""Background stdin reader so that commands can be received during a lottery."""

import queue
import sys
import threading

EOF_MARKER = "__EOF__"


class Console:
    """Reads stdin in a daemon thread and exposes lines through a queue."""

    def __init__(self) -> None:
        self._queue: "queue.Queue[str]" = queue.Queue()
        self._thread = threading.Thread(target=self._reader, name="stdin-reader", daemon=True)
        self._thread.start()

    def _reader(self) -> None:
        try:
            for line in iter(sys.stdin.readline, ""):
                self._queue.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        self._queue.put(EOF_MARKER)

    def read_command(self, block: bool = True) -> str | None:
        """Return the next input line.

        If block is False and no line is available, returns None.
        Raises EOFError when the input stream is closed.
        """
        try:
            line = self._queue.get(block=block)
        except queue.Empty:
            return None
        if line == EOF_MARKER:
            # Keep the marker so every later read also reports the closed input.
            self._queue.put(EOF_MARKER)
            raise EOFError("Input closed")
        return line

    def ask(self, prompt: str) -> str:
        """Print a prompt and wait for a line of input (stripped)."""
        print(prompt, end="", flush=True)
        line = self.read_command(block=True)
        return (line or "").strip()
