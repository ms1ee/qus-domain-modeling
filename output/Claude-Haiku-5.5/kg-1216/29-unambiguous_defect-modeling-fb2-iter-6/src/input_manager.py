"""Command parsing, coordinate validation and command history."""

import logging
import re
from typing import Callable, List, Optional, Tuple

import config

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "s": "start", "start": "start",
    "st": "status", "status": "status",
    "o": "orders", "orders": "orders",
    "r": "riders", "riders": "riders",
    "m": "map", "map": "map",
    "t": "tick", "tick": "tick",
    "h": "history", "history": "history",
    "?": "help", "help": "help",
    "save": "save",
    "q": "quit", "quit": "quit", "exit": "quit",
}

COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


class InputError(ValueError):
    """Raised for malformed commands or invalid input values."""


def split_tokens(text: str) -> List[str]:
    """Split text on whitespace and/or commas, dropping empty tokens."""
    return [token for token in re.split(r"[\s,]+", text.strip()) if token]


class InputManager:
    """Parses user commands and validates order coordinates.

    Attributes:
        command_history: Successfully executed command lines, oldest first.
    """

    def __init__(self, history_limit: int = 200) -> None:
        """Create an input manager.

        Args:
            history_limit: Maximum number of history entries retained.
        """
        self.command_history: List[str] = []
        self.history_limit = history_limit

    def record(self, line: str) -> None:
        """Append a command line to the history."""
        self.command_history.append(line)
        if len(self.command_history) > self.history_limit:
            del self.command_history[0]

    def last_command(self) -> Optional[str]:
        """Return the most recent command line, or None."""
        return self.command_history[-1] if self.command_history else None

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Resolve a command name and its arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple of canonical command name and argument tokens.

        Raises:
            InputError: If the line is empty or the command is unknown.
        """
        tokens = split_tokens(line)
        if not tokens:
            raise InputError("Empty command.")
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            raise InputError(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Exactly four string tokens.

        Returns:
            List of four integers.

        Raises:
            InputError: On wrong count, non-integer values, or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(f"Expected 4 integer coordinates, got {len(tokens)}.")
        values: List[int] = []
        for label, token in zip(COORDINATE_LABELS, tokens):
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"{label} must be an integer, got '{token}'.") from None
            if not 0 <= value <= config.MAP_SIZE:
                raise InputError(
                    f"{label} must be in range 0-{config.MAP_SIZE}, got {value}.")
            values.append(value)
        return values

    def prompt_coordinates(self, reader: Callable[[str], str] = input) -> List[int]:
        """Interactively ask for four coordinates, retrying on invalid input.

        Args:
            reader: Function used to read a line (defaults to ``input``).

        Returns:
            List of four validated integers.

        Raises:
            InputError: If the user cancels by entering an empty line.
        """
        prompt = ("Enter restaurant x, restaurant y, customer x, customer y "
                  f"(0-{config.MAP_SIZE}, blank to cancel): ")
        while True:
            raw = reader(prompt).strip()
            if not raw:
                raise InputError("Order input cancelled.")
            try:
                return self.parse_coordinates(split_tokens(raw))
            except InputError as exc:
                print(f"Invalid input: {exc} Please try again.")
