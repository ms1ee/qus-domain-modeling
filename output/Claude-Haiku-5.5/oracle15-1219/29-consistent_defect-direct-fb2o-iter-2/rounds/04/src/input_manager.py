"""Command parsing, shortcut resolution, input validation and history."""

import logging

from settings import COORD_MAX, COORD_MIN

logger = logging.getLogger(__name__)


class InputError(ValueError):
    """Raised when user input cannot be parsed or validated."""


class InputManager:
    """Parses command lines and keeps the command history.

    Shortcut keys: n=start, s=status, o=orders, r=riders, m=map, t=tick,
    h or ?=help, q=quit/exit.
    """

    COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
                "save", "load", "history", "help", "quit")
    ALIASES = {
        "n": "start",
        "s": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "h": "help",
        "?": "help",
        "q": "quit",
        "exit": "quit",
    }

    def __init__(self, max_history=200):
        """Create an input manager with an empty history.

        Args:
            max_history: Maximum number of remembered commands.
        """
        self.history = []
        self._max_history = max_history

    def read_line(self, prompt="dispatch> "):
        """Read one stripped line from stdin and record it in the history."""
        line = input(prompt).strip()
        if line:
            self.remember(line)
        return line

    def remember(self, line):
        """Append ``line`` to the history, dropping the oldest entries if needed."""
        self.history.append(line)
        if len(self.history) > self._max_history:
            del self.history[: len(self.history) - self._max_history]

    def parse(self, line):
        """Split a command line into a canonical command and its arguments.

        Returns:
            tuple: ``(command, args)``; ``command`` is None when unknown.
        """
        parts = line.strip().split()
        if not parts:
            return None, []
        word = parts[0].lower()
        command = self.ALIASES.get(word, word)
        if command not in self.COMMANDS:
            return None, parts[1:]
        return command, parts[1:]

    @staticmethod
    def parse_int(text, name, low, high):
        """Parse an integer within ``[low, high]``.

        Raises:
            InputError: If the text is not an integer or is out of range.
        """
        try:
            value = int(text)
        except (TypeError, ValueError):
            raise InputError("%s must be an integer, got '%s'" % (name, text))
        if not low <= value <= high:
            raise InputError("%s must be between %d and %d, got %d" % (name, low, high, value))
        return value

    @staticmethod
    def parse_coordinates(tokens, low=COORD_MIN, high=COORD_MAX):
        """Parse four order coordinates from command tokens.

        Commas, brackets and extra spaces are ignored, so ``100,200,300,400``
        and ``[100, 200, 300, 400]`` are both accepted.

        Returns:
            list[int]: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        text = " ".join(tokens)
        for ch in ",[]":
            text = text.replace(ch, " ")
        pieces = text.split()
        if len(pieces) != 4:
            raise InputError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y (got %d)" % len(pieces))
        names = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
        return [InputManager.parse_int(p, n, low, high) for p, n in zip(pieces, names)]
