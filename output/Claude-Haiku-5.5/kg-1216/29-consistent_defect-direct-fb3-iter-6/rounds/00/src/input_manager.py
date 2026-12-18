"""Command parsing, input validation and command history."""

import logging
from typing import List, Optional, Tuple

try:  # Enables line editing and arrow-key history on supporting platforms.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover
    readline = None

logger = logging.getLogger(__name__)

COMMANDS = {
    "start", "status", "orders", "riders", "map", "tick",
    "save", "history", "help", "quit", "exit",
}

ALIASES = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
}

COORD_MIN = 0
COORD_MAX = 1000


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads, parses and validates user commands."""

    def __init__(self, history_size: int = 50) -> None:
        """Create the manager.

        Args:
            history_size: Maximum number of remembered commands.
        """
        self.history: List[str] = []
        self.history_size = history_size

    def read_line(self, prompt: str) -> str:
        """Read a line from stdin, supporting ``!!`` to repeat the last command.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            The stripped input line (may be empty).

        Raises:
            InputError: If ``!!`` is used with empty history.
        """
        line = input(prompt).strip()
        if line == "!!":
            if not self.history:
                raise InputError("No command in history to repeat")
            line = self.history[-1]
            print(f"Repeating: {line}")
        if line:
            self._remember(line)
        return line

    def _remember(self, line: str) -> None:
        """Store a command in the bounded history list."""
        self.history.append(line)
        if len(self.history) > self.history_size:
            del self.history[0]

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and its arguments.

        Args:
            line: Raw command text.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            InputError: If the command is empty or unknown.
        """
        parts = line.split()
        if not parts:
            raise InputError("Empty command")
        word = parts[0].lower()
        command = ALIASES.get(word, word)
        if command not in COMMANDS:
            raise InputError(f"Unknown command '{parts[0]}'. Type 'help' for a list.")
        return command, parts[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer coordinates.

        Args:
            tokens: Raw string tokens.

        Returns:
            List of four integers.

        Raises:
            InputError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected four integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError as exc:
                raise InputError(f"'{token}' is not an integer") from exc
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(
                    f"Coordinate {value} is outside the range {COORD_MIN}-{COORD_MAX}"
                )
            values.append(value)
        return values

    @staticmethod
    def parse_positive_int(tokens: List[str], default: int) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens (may be empty).
            default: Value used when no argument is given.

        Raises:
            InputError: If the argument is not a positive integer.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError as exc:
            raise InputError(f"'{tokens[0]}' is not an integer") from exc
        if value <= 0:
            raise InputError("Value must be a positive integer")
        return value

    def recent_history(self, count: Optional[int] = None) -> List[str]:
        """Return the most recent commands."""
        if count is None:
            return list(self.history)
        return self.history[-count:]
