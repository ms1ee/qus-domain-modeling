"""Command parsing, validation and history for the command line."""

import logging
from typing import List, Tuple

from constants import INPUT_MAX

logger = logging.getLogger(__name__)

COMMANDS = ("start", "status", "orders", "riders", "map", "tick", "run",
            "save", "history", "help", "quit", "exit")

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "ri": "riders",
    "m": "map",
    "t": "tick",
    "r": "run",
    "sv": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputError(ValueError):
    """Raised for invalid user input; the message is shown to the user."""


class InputManager:
    """Reads, normalises and validates user commands.

    Attributes:
        command_history: Non-empty lines entered so far.
    """

    def __init__(self) -> None:
        self.command_history: List[str] = []

    @property
    def history(self) -> List[str]:
        """Copy of the command history."""
        return list(self.command_history)

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read one line from stdin.

        ``!!`` repeats the previous command.  Non-empty lines are recorded
        in the history.

        Raises:
            EOFError / KeyboardInterrupt: Propagated to the caller.
            InputError: If '!!' is used without any history.
        """
        line = input(prompt).strip()
        if line == "!!":
            if not self.command_history:
                raise InputError("No previous command to repeat.")
            line = self.command_history[-1]
            print(f"Repeating: {line}")
        if line:
            self.command_history.append(line)
        return line

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and arguments.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("Empty command.")
        token = tokens[0].lower()
        command = ALIASES.get(token, token)
        if command not in COMMANDS:
            raise InputError(
                f"Unknown command '{tokens[0]}'. Type 'help' for the list.")
        return command, tokens[1:]

    @staticmethod
    def parse_int(token: str, name: str) -> int:
        """Convert a token to an integer with a friendly error message."""
        try:
            return int(token)
        except (TypeError, ValueError):
            raise InputError(f"{name} must be an integer, got '{token}'.")

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four coordinates: restaurant x/y, customer x/y.

        Raises:
            InputError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y.")
        names = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
        values = []
        for token, name in zip(tokens, names):
            value = self.parse_int(token, name)
            if not 0 <= value <= INPUT_MAX:
                raise InputError(
                    f"{name} must be between 0 and {INPUT_MAX}, got {value}.")
            values.append(value)
        return values
