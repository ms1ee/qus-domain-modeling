"""Command parsing, shortcut resolution, history and input validation."""

import re
from typing import List, Optional, Sequence, Tuple

try:
    import readline  # noqa: F401  - enables arrow-key history where available
except ImportError:  # pragma: no cover - not available on some platforms
    readline = None

COORD_MIN = 0
COORD_MAX = 1000

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads, expands and parses user commands."""

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.history: List[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line from stdin, expanding history references.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped (and possibly expanded) command line.
        """
        raw = input(prompt).strip()
        expanded = self.expand_history(raw)
        if expanded:
            self.history.append(expanded)
        return expanded

    def expand_history(self, line: str) -> str:
        """Expand ``!!`` (last command) and ``!n`` (n-th command) shortcuts.

        Args:
            line: Raw input line.

        Returns:
            The expanded command line.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        if line == "!!":
            if not self.history:
                raise InputError("No previous command in history.")
            return self.history[-1]
        match = re.fullmatch(r"!(\d+)", line)
        if match:
            index = int(match.group(1))
            if not 1 <= index <= len(self.history):
                raise InputError(f"No history entry #{index}.")
            return self.history[index - 1]
        return line

    @staticmethod
    def resolve_command(line: str) -> Tuple[Optional[str], List[str]]:
        """Split a line into a canonical command name and its arguments.

        Args:
            line: Command line text.

        Returns:
            ``(command_name, args)``; the name is None for unknown commands.
        """
        parts = line.split()
        if not parts:
            return None, []
        return COMMAND_ALIASES.get(parts[0].lower()), parts[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Accepts space- or comma-separated values.

        Args:
            tokens: Argument tokens.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: On wrong count, non-integer input or out-of-range values.
        """
        parts = " ".join(tokens).replace(",", " ").split()
        if len(parts) != 4:
            raise InputError(f"Expected 4 integer coordinates, got {len(parts)}.")
        values: List[int] = []
        for part in parts:
            if not re.fullmatch(r"[+-]?\d+", part):
                raise InputError(f"'{part}' is not an integer.")
            value = int(part)
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(
                    f"Coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}."
                )
            values.append(value)
        return values
