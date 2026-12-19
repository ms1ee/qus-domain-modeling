"""Command parsing, shortcut handling, and input validation."""

import logging

logger = logging.getLogger(__name__)

MIN_COORD = 0
MAX_COORD = 800
COORD_LABELS = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


class InputManager:
    """Parse user commands and validate their arguments.

    Supports full command names, single-letter aliases, empty input to repeat
    the last command, and ``!!`` to repeat it explicitly.

    Attributes:
        history: List of entered command lines (most recent last).
    """

    COMMANDS = ("start", "status", "orders", "riders", "map", "tick", "save",
                "history", "help", "quit", "exit")
    ALIASES = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "w": "save",
        "h": "help",
        "?": "help",
        "hist": "history",
        "q": "quit",
        "x": "exit",
    }

    def __init__(self, history_limit=200):
        """Create an input manager.

        Args:
            history_limit: Maximum number of history entries kept.
        """
        self.history = []
        self.history_limit = history_limit
        self._last = None

    def _remember(self, text):
        """Store a command line in the history list."""
        self.history.append(text)
        if len(self.history) > self.history_limit:
            del self.history[: len(self.history) - self.history_limit]

    def parse(self, line):
        """Parse one input line into a command and arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command, args)``, or None when there is nothing to run.

        Raises:
            ValueError: If the command is unknown or nothing can be repeated.
        """
        text = (line or "").strip()
        if not text:
            return self._last
        if text == "!!":
            if self._last is None:
                raise ValueError("There is no previous command to repeat.")
            return self._last
        tokens = text.split()
        word = tokens[0].lower()
        word = self.ALIASES.get(word, word)
        if word not in self.COMMANDS:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help' for the list.")
        self._remember(text)
        self._last = (word, tokens[1:])
        return self._last

    @staticmethod
    def validate_coordinate(text, label="coordinate"):
        """Validate one coordinate value.

        Args:
            text: Value to check (string or int).
            label: Name used in error messages.

        Returns:
            The integer value.

        Raises:
            ValueError: If the value is not an integer or is out of range.
        """
        try:
            value = int(text)
        except (TypeError, ValueError):
            raise ValueError(f"{label} '{text}' is not an integer.") from None
        if not MIN_COORD <= value <= MAX_COORD:
            raise ValueError(f"{label} {value} is out of range {MIN_COORD}-{MAX_COORD}.")
        return value

    @classmethod
    def parse_coordinates(cls, values):
        """Parse and validate the four order coordinates.

        Args:
            values: Sequence of tokens. Commas and spaces both separate values.

        Returns:
            List ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count, type, or range is wrong.
        """
        text = " ".join(str(v) for v in values).replace(",", " ")
        tokens = text.split()
        if len(tokens) != 4:
            raise ValueError("start needs exactly 4 integer coordinates: "
                             "restaurant_x restaurant_y customer_x customer_y")
        return [cls.validate_coordinate(tok, label)
                for label, tok in zip(COORD_LABELS, tokens)]

    @staticmethod
    def parse_tick_count(args):
        """Parse the optional tick count argument of the ``tick`` command.

        Args:
            args: Argument list. Empty means one tick.

        Returns:
            Number of ticks (1-10000).

        Raises:
            ValueError: If the argument is not a valid count.
        """
        if not args:
            return 1
        try:
            count = int(args[0])
        except ValueError:
            raise ValueError("tick count must be an integer.") from None
        if not 1 <= count <= 10000:
            raise ValueError("tick count must be between 1 and 10000.")
        return count
