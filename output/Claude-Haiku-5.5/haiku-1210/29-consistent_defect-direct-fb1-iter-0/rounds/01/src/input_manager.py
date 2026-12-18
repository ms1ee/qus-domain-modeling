"""Command parsing, input validation and command history."""

import logging
from typing import List, Optional, Tuple

from path_planner import MAX_COORD, MIN_COORD

try:  # Enables arrow-key history on platforms that support readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history", "hist": "history",
    "save": "save",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputError(ValueError):
    """Raised for invalid user input."""


class InputManager:
    """Parses and validates user commands and records command history."""

    def __init__(self) -> None:
        """Create the manager with an empty history."""
        self.history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one line from standard input and record it in history.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The raw input line (without trailing newline).

        Raises:
            EOFError: When input is closed.
        """
        line = input(prompt)
        if line.strip():
            self.history.append(line.strip())
        return line

    def parse_command(self, line: str) -> Tuple[Optional[str], List[str]]:
        """Split a command line into a canonical command and arguments.

        Args:
            line: Raw user input.

        Returns:
            Tuple ``(command, args)``; command is None for blank input.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            return None, []
        word = tokens[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            raise InputError(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
        return command, tokens[1:]

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Expected to be [restaurant_x, restaurant_y, customer_x,
                customer_y] as strings.

        Returns:
            List of four integers.

        Raises:
            InputError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                f"Expected 4 integers (restaurant_x restaurant_y customer_x "
                f"customer_y), got {len(tokens)} value(s)."
            )
        values = []
        names = ["restaurant_x", "restaurant_y", "customer_x", "customer_y"]
        for name, token in zip(names, tokens):
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"{name} must be an integer, got '{token}'.")
            if not MIN_COORD <= value <= MAX_COORD:
                raise InputError(
                    f"{name} must be between {MIN_COORD} and {MAX_COORD}, got {value}."
                )
            values.append(value)
        return values

    def parse_positive_int(self, tokens: List[str], default: int,
                           maximum: int) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens (may be empty).
            default: Value used when no argument is given.
            maximum: Largest accepted value.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the argument is not an integer in range.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer.")
        if not 1 <= value <= maximum:
            raise InputError(f"Value must be between 1 and {maximum}, got {value}.")
        return value
