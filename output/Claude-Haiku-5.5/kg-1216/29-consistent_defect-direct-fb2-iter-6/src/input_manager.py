"""Command parsing, shortcut handling, history and input validation."""

from __future__ import annotations

import logging
from typing import Any

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "start": "start",
    "s": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "save": "save",
    "history": "history",
    "h": "help",
    "help": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}

COORD_MIN = 0
COORD_MAX = 1000
MAX_TICKS_PER_COMMAND = 10000


class InputCommandError(ValueError):
    """Raised for malformed or invalid user input."""


class InputManager:
    """Reads and validates user commands.

    Attributes:
        prompt: Prompt string shown before each command.
        history: Commands entered this session.
    """

    def __init__(self, prompt: str = "dispatch> ") -> None:
        """Create the input manager.

        Args:
            prompt: Command prompt text.
        """
        self.prompt = prompt
        self.history: list[str] = []

    def read_line(self, prompt: str | None = None) -> str:
        """Read one raw line from standard input.

        Args:
            prompt: Optional prompt override.

        Returns:
            The stripped line.

        Raises:
            EOFError: When input is closed.
        """
        return input(prompt if prompt is not None else self.prompt).strip()

    def next_command(self) -> tuple[str, list[str]]:
        """Read and parse the next command.

        Supports ``!!`` to repeat the previous command.

        Returns:
            ``(command, arguments)``; command is ``""`` for a blank line.

        Raises:
            InputCommandError: For unknown commands or an invalid ``!!``.
        """
        line = self.read_line()
        if not line:
            return "", []
        if line == "!!":
            if not self.history:
                raise InputCommandError("No previous command to repeat.")
            line = self.history[-1]
            print(f"Repeating: {line}")
        self.history.append(line)
        return self.parse_command(line)

    @staticmethod
    def parse_command(line: str) -> tuple[str, list[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw input line.

        Returns:
            ``(command, arguments)``.

        Raises:
            InputCommandError: If the command is unknown.
        """
        parts = line.split()
        key = parts[0].lower()
        command = COMMAND_ALIASES.get(key)
        if command is None:
            raise InputCommandError(
                f"Unknown command '{parts[0]}'. Type 'help' to list commands."
            )
        return command, parts[1:]

    @staticmethod
    def parse_coordinates(tokens: list[str]) -> list[int]:
        """Parse four integer coordinates.

        Accepts spaces or commas as separators.

        Args:
            tokens: Argument tokens.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputCommandError: If the count, type or range is invalid.
        """
        text = " ".join(tokens).replace(",", " ")
        parts = text.split()
        if len(parts) != 4:
            raise InputCommandError(
                "Expected four integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values: list[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise InputCommandError(f"'{part}' is not an integer.")
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputCommandError(
                    f"Coordinate {value} is outside the range {COORD_MIN}-{COORD_MAX}."
                )
            values.append(value)
        return values

    def prompt_coordinates(self) -> list[int]:
        """Interactively ask for the four order coordinates.

        Returns:
            Validated coordinate list.

        Raises:
            InputCommandError: If the entered values are invalid.
        """
        line = self.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y: "
        )
        return self.parse_coordinates([line])

    @staticmethod
    def parse_tick_count(tokens: list[str]) -> int:
        """Parse the optional tick count argument of ``tick``.

        Args:
            tokens: Argument tokens (may be empty).

        Returns:
            Positive number of ticks (default 1).

        Raises:
            InputCommandError: If the value is not a valid positive integer.
        """
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise InputCommandError(f"'{tokens[0]}' is not an integer tick count.")
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise InputCommandError(
                f"Tick count must be between 1 and {MAX_TICKS_PER_COMMAND}."
            )
        return count

    def get_history(self) -> list[str]:
        """Return a copy of the session command history."""
        return list(self.history)
