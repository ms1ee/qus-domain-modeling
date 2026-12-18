"""Command parsing, shortcuts, history and input validation."""

import re

from grid import CoordinateError, validate_coordinate


class InputError(ValueError):
    """Raised for invalid user input."""


COMMANDS = {
    "start", "status", "orders", "riders", "map", "tick",
    "save", "history", "help", "quit", "exit",
}

SHORTCUTS = {
    "s": "start",
    "u": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "v": "save",
    "y": "history",
    "h": "help",
    "q": "quit",
    "e": "exit",
}


class InputManager:
    """Reads, expands and validates user commands."""

    def __init__(self, reader=None):
        """Create the input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader or input
        self.history = []
        self._enable_readline()

    @staticmethod
    def _enable_readline():
        """Enable line editing and arrow-key history when available."""
        try:
            import readline  # noqa: F401  pylint: disable=unused-import
        except ImportError:
            pass

    def read_line(self, prompt="dispatch> "):
        """Read one raw line from the user.

        Raises:
            EOFError: At end of input.
        """
        return self._reader(prompt)

    def submit(self, line):
        """Resolve history expansion and shortcuts for a raw input line.

        Supported forms: ``!!`` (repeat last), ``!n`` (repeat history entry
        n, 1-based), single-letter shortcuts and full command names.

        Returns:
            Tuple ``(command, args)``. ``command`` is None for blank input.

        Raises:
            InputError: For an unknown command or invalid history reference.
        """
        text = line.strip()
        if not text:
            return None, []

        if text == "!!":
            if not self.history:
                raise InputError("No command in history to repeat.")
            text = self.history[-1]
        elif re.fullmatch(r"!\d+", text):
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"History entry {index} does not exist.")
            text = self.history[index - 1]

        tokens = text.split()
        name = tokens[0].lower()
        name = SHORTCUTS.get(name, name)
        if name not in COMMANDS:
            raise InputError(
                f"Unknown command '{tokens[0]}'. Type 'help' for the command list."
            )
        self.history.append(text)
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Parse and validate four integer coordinates.

        Args:
            tokens: Sequence of four strings:
                restaurant_x restaurant_y customer_x customer_y.

        Returns:
            List of four validated integers.

        Raises:
            InputError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected 4 integer coordinates: "
                "restaurant_x restaurant_y customer_x customer_y."
            )
        labels = ["restaurant x", "restaurant y", "customer x", "customer y"]
        values = []
        for token, label in zip(tokens, labels):
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"{label} '{token}' is not an integer.")
            try:
                validate_coordinate(value, label)
            except CoordinateError as exc:
                raise InputError(str(exc))
            values.append(value)
        return values
