"""Command parsing, input validation, shortcuts and command history."""

import logging
import re

from grid import COORD_MAX, COORD_MIN, validate_coordinate

logger = logging.getLogger(__name__)

MAX_HISTORY = 100

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

_COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


class InputManager:
    """Parses user input and keeps the command history."""

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.history: list = []

    @staticmethod
    def read_line(prompt: str = "dispatch> ") -> str:
        """Read one raw line from standard input (stripped)."""
        return input(prompt).strip()

    def expand_history(self, line: str) -> str:
        """Expand history shortcuts ``!!`` (last command) and ``!n`` (n-th).

        Args:
            line: Raw user input.

        Returns:
            The expanded command line, or ``line`` unchanged.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        if line == "!!":
            if not self.history:
                raise ValueError("no previous command in history")
            return self.history[-1]
        match = re.fullmatch(r"!(\d+)", line)
        if match:
            index = int(match.group(1))
            if not 1 <= index <= len(self.history):
                raise ValueError(f"history entry {index} does not exist")
            return self.history[index - 1]
        return line

    def record(self, line: str) -> None:
        """Append a command to the history, bounded by ``MAX_HISTORY``."""
        if not line:
            return
        self.history.append(line)
        if len(self.history) > MAX_HISTORY:
            del self.history[: len(self.history) - MAX_HISTORY]

    @staticmethod
    def parse_command(line: str) -> tuple:
        """Split a command line into ``(command, arguments)``.

        Command names are case-insensitive and shortcut keys are expanded.
        """
        parts = line.split()
        if not parts:
            return "", []
        command = parts[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, parts[1:]

    @staticmethod
    def parse_coordinates(tokens) -> list:
        """Parse four integer coordinates ``[rx, ry, cx, cy]``.

        Brackets, commas and parentheses are treated as separators.

        Raises:
            ValueError: If the count is wrong, a token is not an integer, or a
                coordinate is outside 0-800.
        """
        text = " ".join(tokens)
        text = re.sub(r"[\[\](),]", " ", text)
        parts = text.split()
        if len(parts) != 4:
            raise ValueError(
                f"expected 4 integers [restaurant_x restaurant_y customer_x "
                f"customer_y], got {len(parts)}"
            )
        values = []
        for label, token in zip(_COORD_LABELS, parts):
            try:
                number = int(token)
            except ValueError:
                raise ValueError(f"{label} '{token}' is not an integer") from None
            try:
                values.append(validate_coordinate(number, label))
            except ValueError as exc:
                raise ValueError(str(exc)) from None
        return values

    def prompt_coordinates(self):
        """Interactively ask for order coordinates until valid or cancelled.

        Returns:
            A list of four integers, or None if the user cancelled with a blank
            line.
        """
        prompt = (
            f"Enter restaurant_x restaurant_y customer_x customer_y "
            f"({COORD_MIN}-{COORD_MAX}), blank to cancel: "
        )
        while True:
            line = input(prompt).strip()
            if not line:
                return None
            try:
                return self.parse_coordinates(line.split())
            except ValueError as exc:
                print(f"Invalid input: {exc}. Try again.")
