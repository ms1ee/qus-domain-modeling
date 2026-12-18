"""Command parsing, shortcut resolution, history and input validation."""

import logging

import grid

try:  # readline is unavailable on some Windows Python builds
    import readline  # noqa: F401  - enables line editing and history
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "history": "history", "hi": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputManager:
    """Reads, records and parses user commands."""

    def __init__(self):
        """Create the input manager with an empty command history."""
        self.history = []

    def read_line(self, prompt):
        """Read one line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            str: The stripped line (may be empty).

        Raises:
            EOFError: At end of input.
            KeyboardInterrupt: If interrupted by the user.
        """
        line = input(prompt).strip()
        if line:
            self.history.append(line)
        return line

    def expand_history(self, line):
        """Expand the ``!!`` shortcut to the previous command.

        Args:
            line: Raw input line.

        Returns:
            str: The expanded line, or the input unchanged.
        """
        if line == "!!" and self.history:
            return self.history[-1]
        return line

    @staticmethod
    def parse_command(line):
        """Split a line into a canonical command name and arguments.

        Args:
            line: Input line.

        Returns:
            tuple: ``(command_name_or_None, argument_list)``.
        """
        tokens = line.split()
        if not tokens:
            return None, []
        name = COMMAND_ALIASES.get(tokens[0].lower())
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of four string tokens
                ``[rx, ry, cx, cy]``.

        Returns:
            list: Four integers.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range input.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y "
                f"customer_x customer_y (got {len(tokens)})")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= grid.MAP_SIZE:
                raise ValueError(
                    f"coordinate {value} out of range 0-{grid.MAP_SIZE}")
            values.append(value)
        return values

    @staticmethod
    def parse_positive_int(tokens, default=1, maximum=10000):
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument list (uses the first element if present).
            default: Value used when no argument is given.
            maximum: Upper bound for the value.

        Returns:
            int: The parsed value.

        Raises:
            ValueError: If the value is not a positive integer.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise ValueError(f"'{tokens[0]}' is not an integer") from None
        if value <= 0 or value > maximum:
            raise ValueError(f"value must be between 1 and {maximum}")
        return value
