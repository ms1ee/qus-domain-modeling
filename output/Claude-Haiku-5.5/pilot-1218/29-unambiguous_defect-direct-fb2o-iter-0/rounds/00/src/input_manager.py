"""Command parsing, coordinate input validation, and command history."""

import logging
import re

from order_model import validate_coordinates

logger = logging.getLogger(__name__)

COMMAND_NAMES = ("start", "status", "orders", "riders", "map", "tick",
                 "save", "history", "help", "quit")

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "hi": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "exit": "quit",
    "x": "quit",
}

_SPLIT_PATTERN = re.compile(r"[\s,]+")
_CANCEL_WORDS = ("cancel", "c", "q", "")


class InputManager:
    """Reads and validates user commands and coordinates."""

    def __init__(self, reader=input, writer=print):
        """Create the input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
            writer: Callable used to print messages (defaults to ``print``).
        """
        self._reader = reader
        self._writer = writer
        self.history = []
        self._enable_line_editing()

    @staticmethod
    def _enable_line_editing():
        """Enable arrow-key history editing when readline is available."""
        try:
            import readline  # noqa: F401
        except ImportError:
            logger.debug("readline not available; line editing disabled")

    def read_command(self):
        """Read one command line from the user.

        Returns:
            tuple[str, list[str]]: (canonical command name, arguments).
            An empty line yields ("", []).

        Raises:
            EOFError: When the input stream is closed.
        """
        line = self._reader("dispatch> ")
        return self.parse_command_line(line)

    def parse_command_line(self, line):
        """Parse a raw command line, record it in history, and normalise it.

        Returns:
            tuple[str, list[str]]: (canonical command name, arguments).
        """
        text = (line or "").strip()
        if not text:
            return "", []
        self.history.append(text)
        parts = text.split()
        word = parts[0].lower()
        name = ALIASES.get(word, word)
        return name, parts[1:]

    def parse_coordinates(self, tokens):
        """Parse four integer coordinates from tokens or a raw string.

        Accepts whitespace- or comma-separated values.

        Args:
            tokens: List of strings or a single string.

        Returns:
            list[int]: Validated coordinates [rx, ry, cx, cy].

        Raises:
            ValueError: On wrong count, non-integer, or out-of-range values.
        """
        if isinstance(tokens, (list, tuple)):
            text = " ".join(str(t) for t in tokens)
        else:
            text = str(tokens)
        pieces = [p for p in _SPLIT_PATTERN.split(text.strip()) if p]
        if len(pieces) != 4:
            raise ValueError(
                "expected 4 integers (restaurant_x restaurant_y "
                f"customer_x customer_y), got {len(pieces)}")
        values = []
        for piece in pieces:
            try:
                values.append(int(piece))
            except ValueError:
                raise ValueError(f"'{piece}' is not an integer") from None
        return validate_coordinates(values)

    def prompt_coordinates(self):
        """Prompt repeatedly until valid coordinates or cancellation.

        Returns:
            list[int] | None: Validated coordinates, or None if cancelled.

        Raises:
            EOFError: When the input stream is closed.
        """
        self._writer("Enter restaurant_x restaurant_y customer_x customer_y "
                     "(0-800), or 'cancel':")
        while True:
            line = self._reader("coords> ").strip()
            if line.lower() in _CANCEL_WORDS:
                return None
            try:
                return self.parse_coordinates(line)
            except ValueError as exc:
                self._writer(f"Invalid input: {exc}. "
                             "Try again or type 'cancel'.")

    def history_lines(self):
        """Return the command history as numbered strings."""
        return [f"{index:>4}  {line}"
                for index, line in enumerate(self.history, start=1)]
