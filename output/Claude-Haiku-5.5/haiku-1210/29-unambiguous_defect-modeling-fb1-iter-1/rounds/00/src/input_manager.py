"""Command parsing, shortcut resolution, history, and input validation."""

import logging

import config
from order import validate_coordinates

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "t": "tick",
    "m": "map",
    "c": "check",
    "sv": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

COMMANDS = (
    "start", "status", "orders", "riders", "tick", "map", "check",
    "save", "history", "help", "quit", "exit",
)


class InputManager:
    """Parses user commands and validates coordinate input.

    Attributes:
        command_history (list[str]): Previously entered command lines.
    """

    def __init__(self):
        self.command_history = []

    def parse(self, line):
        """Parse one input line into a canonical command and arguments.

        Supports shortcut keys (for example ``s`` for ``start``) and ``!!`` to
        repeat the previous command.

        Args:
            line: Raw text entered by the user.

        Returns:
            tuple[str, list[str]] | None: ``(command, args)``, or None for an
            empty line.

        Raises:
            ValueError: For an unknown command or an empty history.
        """
        text = line.strip()
        if not text:
            return None
        if text == "!!":
            if not self.command_history:
                raise ValueError("no previous command to repeat")
            text = self.command_history[-1]
        else:
            self._remember(text)
        tokens = text.split()
        name = tokens[0].lower()
        command = COMMAND_ALIASES.get(name, name)
        if command not in COMMANDS:
            raise ValueError(f"unknown command '{tokens[0]}'; type 'help' for a list")
        return command, tokens[1:]

    def parse_coordinates(self, tokens):
        """Convert four textual tokens into validated integer coordinates.

        Args:
            tokens: Sequence of four strings.

        Returns:
            tuple[int, int, int, int]: Validated coordinates.

        Raises:
            ValueError: If the count, type, or range is invalid.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x "
                f"customer_y) but got {len(tokens)}")
        values = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
        return validate_coordinates(values)

    def read_coordinates(self, read_line):
        """Prompt repeatedly until four valid integers are entered.

        Args:
            read_line: Callable taking a prompt and returning a string.

        Returns:
            tuple | None: Validated coordinates, or None when the user cancels
            with an empty line.
        """
        prompt = ("Enter restaurant_x restaurant_y customer_x customer_y "
                  "(0-800, blank to cancel): ")
        while True:
            text = read_line(prompt).strip()
            if not text:
                return None
            try:
                return self.parse_coordinates(text.split())
            except ValueError as exc:
                print(f"Invalid input: {exc}. Try again or press Enter to cancel.")

    def _remember(self, text):
        """Append a command to the history, respecting the size limit."""
        self.command_history.append(text)
        while len(self.command_history) > config.HISTORY_LIMIT:
            self.command_history.pop(0)
