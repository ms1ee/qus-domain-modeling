"""Command parsing, shortcut resolution, history and input validation."""

import re
from typing import Callable, List, Sequence, Tuple

COORD_MIN = 0
COORD_MAX = 1000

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
    "q": "quit",
    "e": "exit",
}


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


def parse_coordinates(tokens: Sequence[str]) -> List[int]:
    """Validate four coordinate tokens.

    Args:
        tokens: Textual tokens, expected to be four integers.

    Returns:
        List of four integers.

    Raises:
        InputError: If the count, type or range is invalid.
    """
    if len(tokens) != 4:
        raise InputError("expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
    values: List[int] = []
    for token in tokens:
        try:
            value = int(token)
        except ValueError:
            raise InputError(f"'{token}' is not an integer")
        if not COORD_MIN <= value <= COORD_MAX:
            raise InputError(f"coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}")
        values.append(value)
    return values


class InputManager:
    """Handles reading, parsing and recording user commands."""

    def __init__(self, max_history: int = 100) -> None:
        """Create the input manager.

        Args:
            max_history: Maximum number of commands kept in history.
        """
        self.command_history: List[str] = []
        self.max_history = max_history

    def expand(self, line: str) -> str:
        """Expand history shortcuts ``!!`` (last command) and ``!n`` (n-th command).

        Args:
            line: Raw input line.

        Returns:
            The expanded command line.

        Raises:
            InputError: If the history reference is invalid.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.command_history:
                raise InputError("no previous command in history")
            return self.command_history[-1]
        if re.fullmatch(r"!\d+", stripped):
            index = int(stripped[1:])
            if not 1 <= index <= len(self.command_history):
                raise InputError(f"history entry {index} does not exist")
            return self.command_history[index - 1]
        return line

    def record(self, line: str) -> None:
        """Add a non-empty command to the history, trimming old entries."""
        if not line.strip():
            return
        self.command_history.append(line.strip())
        if len(self.command_history) > self.max_history:
            del self.command_history[0]

    @staticmethod
    def parse(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple ``(command, args)``. Shortcut aliases are resolved.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        command = tokens[0].lower()
        command = ALIASES.get(command, command)
        return command, tokens[1:]

    @staticmethod
    def read_coordinates(reader: Callable[[str], str]) -> List[int]:
        """Prompt the user for four coordinates and validate them.

        Args:
            reader: Callable that displays a prompt and returns the typed line
                (normally ``input``).

        Returns:
            Four validated integers.

        Raises:
            InputError: If the entered text is invalid.
        """
        text = reader("Enter restaurant_x restaurant_y customer_x customer_y (0-1000): ")
        tokens = [t for t in re.split(r"[\s,]+", text.strip()) if t]
        return parse_coordinates(tokens)
