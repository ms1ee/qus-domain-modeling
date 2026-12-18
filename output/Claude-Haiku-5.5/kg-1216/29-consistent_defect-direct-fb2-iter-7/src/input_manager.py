"""Command parsing, input validation and command history."""

import logging
import re
from typing import List, Tuple

import globalvar
from config import COORD_INPUT_MAX, COORD_INPUT_MIN

try:  # Optional line editing and history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save", "w": "save",
    "check": "check",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORD_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads, validates and parses user commands.

    Attributes:
        history: Executed command lines, oldest first.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.history: List[str] = []

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read one command line, supporting ``!!`` and ``!n`` recall.

        Args:
            prompt: Prompt text.

        Returns:
            The command line to execute (may be empty).

        Raises:
            EOFError: When input is closed.
            InputError: When a history shortcut cannot be resolved.
        """
        line = input(prompt).strip()
        if line == "!!":
            if not self.history:
                raise InputError("no previous command in history")
            line = self.history[-1]
            print(f"Repeating: {line}")
        elif re.fullmatch(r"!\d+", line):
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"history entry {index} does not exist")
            line = self.history[index - 1]
            print(f"Repeating: {line}")
        if line:
            self.history.append(line)
        return line

    def prompt(self, text: str) -> str:
        """Read a line without recording it in the command history.

        Args:
            text: Prompt text.

        Returns:
            The stripped input line.
        """
        return input(text).strip()

    @staticmethod
    def resolve_command(name: str) -> str:
        """Map a command name or shortcut to its canonical name.

        Args:
            name: Typed command word.

        Returns:
            Canonical command name.

        Raises:
            InputError: If the command is unknown.
        """
        key = name.lower()
        if key not in COMMAND_ALIASES:
            raise InputError(f"unknown command '{name}' (type 'help' for the list)")
        return COMMAND_ALIASES[key]

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            InputError: If the line is empty or the command is unknown.
        """
        tokens = [token for token in re.split(r"[\s,]+", line.strip()) if token]
        if not tokens:
            raise InputError("empty command")
        return self.resolve_command(tokens[0]), tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer coordinates.

        Args:
            tokens: Four textual values.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: On wrong count, non-integer values or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x customer_y), got {len(tokens)}"
            )
        values: List[int] = []
        for name, token in zip(COORD_NAMES, tokens):
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"{name} must be an integer, got '{token}'") from None
            if not COORD_INPUT_MIN <= value <= COORD_INPUT_MAX:
                raise InputError(
                    f"{name} must be within {COORD_INPUT_MIN}-{COORD_INPUT_MAX}, got {value}"
                )
            values.append(value)
        return values

    @staticmethod
    def parse_positive_int(tokens: List[str], default: int, maximum: int) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument list (only the first element is used).
            default: Value used when no argument is given.
            maximum: Largest accepted value.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the value is not an integer in ``[1, maximum]``.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"expected an integer, got '{tokens[0]}'") from None
        if not 1 <= value <= maximum:
            raise InputError(f"value must be between 1 and {maximum}, got {value}")
        return value
