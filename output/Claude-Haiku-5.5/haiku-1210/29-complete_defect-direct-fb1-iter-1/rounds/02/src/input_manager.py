"""Command parsing, coordinate validation and command history."""

import re

import grid

try:  # Enables arrow-key editing and history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

COMMAND_ALIASES = {
    "start": "start", "n": "start",
    "status": "status", "s": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "wait": "wait", "w": "wait",
    "save": "save",
    "history": "history", "h": "history",
    "help": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORD_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


class InputError(Exception):
    """Raised for malformed user input; the message is shown to the user."""


class InputManager:
    """Reads, expands and validates user commands.

    Attributes:
        history: Previously executed command lines (oldest first).
    """

    def __init__(self, reader=input, max_history=100):
        """Create an input manager.

        Args:
            reader: Callable used to read a line (default: ``input``).
            max_history: Maximum number of remembered commands.
        """
        self._reader = reader
        self._max_history = max_history
        self.history = []

    def read_line(self, prompt=""):
        """Read one line from the user and strip surrounding whitespace."""
        return self._reader(prompt).strip()

    def expand(self, line):
        """Expand history shortcuts ``!!`` and ``!n``.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        text = line.strip()
        if text == "!!":
            if not self.history:
                raise InputError("no previous command in history")
            return self.history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"no history entry {index}")
            return self.history[index - 1]
        return text

    def record(self, line):
        """Append an executed command to the history."""
        self.history.append(line)
        overflow = len(self.history) - self._max_history
        if overflow > 0:
            del self.history[:overflow]

    def parse_command(self, line):
        """Split a command line into a canonical command and arguments.

        Returns:
            Tuple ``(command, args)``; ``command`` is None for blank input.

        Raises:
            InputError: If the command is unknown.
        """
        parts = line.split()
        if not parts:
            return None, []
        word = parts[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            raise InputError(f"unknown command '{word}' (type 'help')")
        return command, parts[1:]

    def parse_coordinates(self, text):
        """Parse four integer coordinates separated by spaces or commas.

        Args:
            text: Input such as ``"100 200 300 400"`` or ``"100,200,300,400"``.

        Returns:
            Tuple ``(restaurant_pos, customer_pos)`` of ``[x, y]`` lists.

        Raises:
            InputError: On wrong token count, non-integer or out-of-range.
        """
        tokens = [t for t in re.split(r"[\s,]+", text.strip()) if t]
        if len(tokens) != 4:
            raise InputError(
                "expected 4 integers: restaurant_x restaurant_y "
                f"customer_x customer_y (got {len(tokens)})")
        values = []
        for token, name in zip(tokens, COORD_NAMES):
            try:
                value = int(token)
            except ValueError:
                raise InputError(
                    f"{name} must be an integer, got '{token}'") from None
            try:
                grid.validate_coordinate(value, name)
            except grid.CoordinateError as exc:
                raise InputError(str(exc)) from None
            values.append(value)
        return [values[0], values[1]], [values[2], values[3]]

    def parse_count(self, args, default=1, maximum=1000):
        """Parse an optional positive tick count argument.

        Raises:
            InputError: If the argument is not a valid count.
        """
        if not args:
            return default
        token = args[0]
        if not token.isdigit():
            raise InputError(f"tick count must be a positive integer, "
                             f"got '{token}'")
        count = int(token)
        if not 1 <= count <= maximum:
            raise InputError(f"tick count must be between 1 and {maximum}")
        return count
