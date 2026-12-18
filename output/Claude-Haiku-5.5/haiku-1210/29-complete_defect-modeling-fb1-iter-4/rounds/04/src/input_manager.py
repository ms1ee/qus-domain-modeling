"""Input manager: command parsing, shortcuts, history, and coordinate validation."""

from __future__ import annotations

import logging
from typing import Callable, List, Optional, Tuple

from config import MAP_SIZE

try:  # Enables line editing and history recall on platforms that provide it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}
COMMANDS = {"start", "status", "orders", "riders", "map", "tick",
            "history", "help", "quit", "exit"}
COORD_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads and validates user commands.

    Attributes:
        command_history: Successfully parsed commands, in order.
        last_command: The most recent successfully parsed command.
    """

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create an input manager.

        Args:
            reader: Function used to read a line (injectable for testing).
        """
        self.command_history: List[str] = []
        self.last_command: str = ""
        self._reader = reader

    def read_line(self, prompt: str = "> ") -> str:
        """Read one line; EOF is treated as the quit command."""
        try:
            return self._reader(prompt)
        except EOFError:
            return "quit"
        except KeyboardInterrupt:
            print()
            return "quit"

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Parse a raw input line into a command name and arguments.

        Supports shortcut aliases and the ``!!`` repeat shortcut.

        Returns:
            ``(command, args)``; command is "" for blank input.

        Raises:
            InputError: If the command is unknown or ``!!`` has no history.
        """
        text = line.strip()
        if not text:
            return "", []
        if text == "!!":
            if not self.last_command:
                raise InputError("No previous command to repeat.")
            text = self.last_command
        parts = text.split()
        name = parts[0].lower()
        name = COMMAND_ALIASES.get(name, name)
        if name not in COMMANDS:
            raise InputError(f"Unknown command '{parts[0]}'. Type 'help' for a list of commands.")
        self.command_history.append(text)
        self.last_command = text
        return name, parts[1:]

    @staticmethod
    def parse_coordinate(token: str) -> int:
        """Parse one coordinate token and check it is an integer in 0-800.

        Raises:
            InputError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except ValueError as exc:
            raise InputError(f"'{token}' is not an integer.") from exc
        if not 0 <= value <= MAP_SIZE:
            raise InputError(f"Coordinate {value} is out of range 0-{MAP_SIZE}.")
        return value

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate exactly four coordinate tokens.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: On wrong count, non-integer, or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError("start needs 4 integers: restaurant_x restaurant_y customer_x customer_y")
        return [self.parse_coordinate(token) for token in tokens]

    def prompt_coordinates(self) -> List[int]:
        """Interactively prompt for the four coordinates, re-asking on error."""
        values: List[int] = []
        for label in COORD_LABELS:
            while True:
                token = self.read_line(f"{label} (0-{MAP_SIZE}): ").strip()
                try:
                    values.append(self.parse_coordinate(token))
                    break
                except InputError as exc:
                    print(f"Error: {exc} Please try again.")
        return values

    def history_lines(self) -> List[str]:
        """Return numbered command history lines."""
        return [f"{index:>3}  {command}" for index, command in enumerate(self.command_history, 1)]
