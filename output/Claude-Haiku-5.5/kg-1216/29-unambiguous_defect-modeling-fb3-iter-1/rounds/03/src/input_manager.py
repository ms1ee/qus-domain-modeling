"""Command parsing, input validation and command history."""

import logging

from grid import is_valid_coordinate

try:  # Enables arrow-key history on platforms that support readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - e.g. Windows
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
    "history": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        command_history (list[str]): Accepted command lines in order.
        last_command (str | None): The most recent accepted command.
    """

    def __init__(self):
        self.command_history = []
        self.last_command = None

    @staticmethod
    def read_line(prompt="> "):
        """Read one line from standard input; EOF is treated as ``quit``."""
        try:
            return input(prompt)
        except EOFError:
            return "quit"

    def parse(self, line):
        """Parse a raw command line.

        Supports the ``!!`` shortcut to repeat the previous command.

        Args:
            line: Raw text entered by the user.

        Returns:
            tuple[str | None, list[str]]: Canonical command name (None for an
            empty line) and its argument tokens.

        Raises:
            ValueError: If the command is unknown or no previous command exists.
        """
        text = line.strip()
        if not text:
            return None, []
        if text == "!!":
            if self.last_command is None:
                raise ValueError("No previous command to repeat.")
            text = self.last_command
        tokens = text.split()
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            raise ValueError(
                f"Unknown command '{tokens[0]}'. Type 'help' for a list of commands."
            )
        self.command_history.append(text)
        self.last_command = text
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            list[int]: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: With a clear message if the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y."
            )
        values = []
        for token, label in zip(tokens, COORD_LABELS):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"{label} must be an integer, got '{token}'.") from None
            if not is_valid_coordinate(value):
                raise ValueError(f"{label} {value} is out of range 0-800.")
            values.append(value)
        return values
