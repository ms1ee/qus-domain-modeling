"""Input handling: command parsing, history and validation."""

COMMAND_ALIASES = {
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

COORD_MIN = 0
COORD_MAX = 1000
MAX_TICKS_PER_COMMAND = 10000
HISTORY_LIMIT = 200


class InputManager:
    """Parses user commands and validates their arguments."""

    def __init__(self):
        """Create an empty command history."""
        self._history = []

    def resolve(self, line):
        """Expand history shortcuts such as ``!!`` into the actual command.

        Args:
            line: Raw input line.

        Returns:
            The command text to execute.

        Raises:
            ValueError: If ``!!`` is used with an empty history.
        """
        text = line.strip()
        if text == "!!":
            if not self._history:
                raise ValueError("no previous command to repeat")
            return self._history[-1]
        return text

    def record(self, line):
        """Append an executed command to the history.

        Args:
            line: Command text that was executed.
        """
        self._history.append(line)
        if len(self._history) > HISTORY_LIMIT:
            del self._history[0]

    def history(self):
        """Return a copy of the command history."""
        return list(self._history)

    @staticmethod
    def command_name(word):
        """Map a command word or shortcut to its full command name.

        Args:
            word: Command word typed by the user.

        Returns:
            Full command name in lower case.
        """
        lowered = word.lower()
        return COMMAND_ALIASES.get(lowered, lowered)

    @staticmethod
    def parse_coordinates(tokens):
        """Parse and validate four restaurant/customer coordinates.

        Accepts whitespace- or comma-separated values.

        Args:
            tokens: Sequence of string tokens.

        Returns:
            List of four integers
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: On wrong count, non-integer values or values outside
                the range 0-1000.
        """
        text = " ".join(tokens).replace(",", " ").split()
        if len(text) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in text:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}"
                )
            values.append(value)
        return values

    @staticmethod
    def parse_tick_count(args):
        """Parse the optional tick count argument of the ``tick`` command.

        Args:
            args: List of argument tokens.

        Returns:
            Number of ticks to advance (default 1).

        Raises:
            ValueError: If the value is not a positive integer within limits.
        """
        if not args:
            return 1
        try:
            count = int(args[0])
        except ValueError:
            raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        return count
