"""Command parsing, shortcut resolution, history and input validation."""

import logging

from path_planner import MAP_SIZE

logger = logging.getLogger(__name__)

COMMANDS = (
    "start", "status", "orders", "riders", "map", "tick",
    "save", "history", "help", "quit", "exit",
)
ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
    "hist": "history",
}
MAX_TICKS_PER_COMMAND = 1000


class InputManager:
    """Parse user commands, validate arguments and manage command history."""

    def __init__(self):
        """Create an input manager with an empty history."""
        self.history = []

    def read_line(self, prompt="dispatch> "):
        """Read one raw line from standard input.

        Raises:
            EOFError: When input is closed.
        """
        return input(prompt)

    def add_history(self, line):
        """Append a non-empty command line to the history."""
        if line.strip():
            self.history.append(line.strip())

    def expand_history(self, line):
        """Resolve ``!!`` and ``!n`` references to history entries.

        Raises:
            ValueError: If the reference is invalid.
        """
        text = line.strip()
        if text == "!!":
            if not self.history:
                raise ValueError("History is empty")
            return self.history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"No history entry {index}")
            return self.history[index - 1]
        return line

    def parse_command(self, line):
        """Split a command line into a canonical command and arguments.

        Returns:
            Tuple ``(command, args)``. ``command`` is "" for empty input.

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        if name not in COMMANDS:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
        return name, tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates in the range 0-800.

        Returns:
            List of four ints ``[rx, ry, cx, cy]``.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise ValueError(f"Expected 4 coordinates, got {len(tokens)}")
        values = []
        labels = ("restaurant x", "restaurant y", "customer x", "customer y")
        for token, label in zip(tokens, labels):
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"{label} must be an integer, got '{token}'")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"{label} {value} is out of range 0-{MAP_SIZE}"
                )
            values.append(value)
        return values

    def prompt_coordinates(self, reader=None):
        """Ask the user for four coordinates interactively.

        Args:
            reader: Callable used to read input (defaults to ``input``).

        Returns:
            List of four validated ints.
        """
        reader = reader or input
        text = reader(
            "Enter restaurant_x restaurant_y customer_x customer_y: "
        )
        return self.parse_coordinates(text.split())

    def parse_tick_count(self, args):
        """Parse the optional argument of the ``tick`` command.

        Raises:
            ValueError: If the value is not a positive integer within limits.
        """
        if not args:
            return 1
        if len(args) > 1:
            raise ValueError("tick takes at most one argument")
        try:
            count = int(args[0])
        except ValueError:
            raise ValueError(f"tick count must be an integer, got '{args[0]}'")
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        return count
