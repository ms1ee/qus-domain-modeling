"""Command parsing, shortcut expansion, history and input validation."""

import logging
from typing import List, Tuple

logger = logging.getLogger("dispatch.input")

COORD_MIN = 0
COORD_MAX = 1000
HISTORY_LIMIT = 200

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "w": "wait",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "save": "save",
    "q": "quit",
    "x": "exit",
}


class InputError(ValueError):
    """Raised for user input that cannot be parsed or is out of range."""


class InputManager:
    """Reads, expands, records and parses user commands."""

    def __init__(self, history_limit: int = HISTORY_LIMIT) -> None:
        """Create an input manager with an empty command history."""
        self.history: List[str] = []
        self.history_limit = history_limit

    def read_line(self, prompt: str = "> ") -> str:
        """Read one line from standard input.

        Raises:
            EOFError: When input is closed.
        """
        return input(prompt).strip()

    def expand(self, line: str) -> str:
        """Expand history shortcuts ``!!`` and ``!n`` into the stored command.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            return self.history[-1]
        if stripped.startswith("!") and stripped[1:].isdigit():
            index = int(stripped[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"no history entry {index}")
            return self.history[index - 1]
        return stripped

    def remember(self, line: str) -> None:
        """Store a non-empty command in history, trimming to the limit."""
        if not line:
            return
        self.history.append(line)
        if len(self.history) > self.history_limit:
            del self.history[0]

    @staticmethod
    def parse(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and its arguments."""
        parts = line.replace(",", " ").split()
        if not parts:
            return "", []
        command = parts[0].lower()
        return ALIASES.get(command, command), parts[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer tokens within the 0-1000 range.

        Raises:
            InputError: On wrong count, non-integer token or out-of-range value.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(f"{value} is out of range {COORD_MIN}-{COORD_MAX}")
            values.append(value)
        return values

    @staticmethod
    def parse_count(tokens: List[str], default: int = 1, maximum: int = 1000) -> int:
        """Parse an optional positive tick count argument."""
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= value <= maximum:
            raise InputError(f"count must be between 1 and {maximum}")
        return value
