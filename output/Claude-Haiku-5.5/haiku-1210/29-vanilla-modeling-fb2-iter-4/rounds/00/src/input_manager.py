"""Command parsing, shortcut resolution, history and input validation."""

from order_model import MAP_SIZE

COMMAND_ALIASES = {
    "a": "start",
    "start": "start",
    "s": "status",
    "status": "status",
    "o": "orders",
    "orders": "orders",
    "r": "riders",
    "riders": "riders",
    "m": "map",
    "map": "map",
    "t": "tick",
    "tick": "tick",
    "h": "history",
    "history": "history",
    "?": "help",
    "help": "help",
    "q": "quit",
    "quit": "quit",
    "exit": "quit",
}

COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x",
                     "customer y")
MAX_HISTORY = 200


class InputManager:
    """Parses user commands and validates their arguments.

    Attributes:
        command_history (list[str]): Previously entered command lines.
    """

    def __init__(self):
        """Create an input manager with an empty history."""
        self.command_history = []

    def record(self, line):
        """Append a command line to the history (bounded in size)."""
        self.command_history.append(line)
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[0]

    def parse_command(self, line):
        """Split a line into a canonical command name and arguments.

        Args:
            line: Raw user input.

        Returns:
            tuple[str, list[str]]: Canonical command and argument tokens.
        """
        parts = line.strip().split()
        if not parts:
            return "", []
        name = parts[0].lower()
        return COMMAND_ALIASES.get(name, name), parts[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            list[int]: The parsed coordinates.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integer coordinates, got {len(tokens)}")
        values = []
        for label, token in zip(COORDINATE_LABELS, tokens):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(
                    f"{label} must be an integer, got '{token}'") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"{label} {value} out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    @staticmethod
    def parse_tick_count(tokens):
        """Parse the optional tick count argument of the ``tick`` command.

        Returns:
            int: Number of ticks (1-1000, default 1).

        Raises:
            ValueError: If the argument is not an integer in range.
        """
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise ValueError(
                f"tick count must be an integer, got '{tokens[0]}'") from None
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        return count
