"""Command parsing, shortcut resolution and input validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

COORD_MIN = 0
COORD_MAX = 1000
TICK_MAX = 1000


class CommandError(Exception):
    """Raised when user input cannot be turned into a valid command."""


@dataclass
class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name (for example ``start``).
        arguments: Integer arguments.
        text_args: Raw textual arguments (for example a file name).
    """

    name: str
    arguments: List[int] = field(default_factory=list)
    text_args: List[str] = field(default_factory=list)


COMMAND_ALIASES = {
    "start": "start",
    "n": "start",
    "status": "status",
    "s": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "save": "save",
    "w": "save",
    "history": "history",
    "help": "help",
    "h": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}

_NO_ARGUMENT_COMMANDS = {"status", "orders", "riders", "map", "history",
                         "help", "quit"}


class InputManager:
    """Parses raw input lines and keeps the command history.

    Attributes:
        command_history: Every accepted input line, in order.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.command_history: List[str] = []

    @staticmethod
    def parse_int(token: str) -> int:
        """Convert a token to an integer.

        Args:
            token: Text to convert.

        Returns:
            The integer value.

        Raises:
            CommandError: If the token is not an integer.
        """
        try:
            return int(token)
        except ValueError as exc:
            raise CommandError(f"'{token}' is not an integer") from exc

    @staticmethod
    def validate_coordinates(values: List[int]) -> List[int]:
        """Check that exactly four coordinates in range were supplied.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            A copy of the validated list.

        Raises:
            CommandError: On wrong count or out-of-range values.
        """
        if len(values) != 4:
            raise CommandError("expected 4 coordinates: restaurant_x "
                               "restaurant_y customer_x customer_y")
        for value in values:
            if not COORD_MIN <= value <= COORD_MAX:
                raise CommandError(f"coordinate {value} is out of range "
                                   f"{COORD_MIN}-{COORD_MAX}")
        return list(values)

    def parse(self, line: str) -> Command:
        """Parse one input line into a ``Command``.

        ``!!`` repeats the previous command.

        Args:
            line: Raw user input.

        Returns:
            The parsed command.

        Raises:
            CommandError: If the input is empty, unknown or malformed.
        """
        text = (line or "").strip()
        if not text:
            raise CommandError("empty command")
        if text == "!!":
            if not self.command_history:
                raise CommandError("no previous command to repeat")
            text = self.command_history[-1]
        self.command_history.append(text)
        tokens = text.split()
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            raise CommandError(f"unknown command '{tokens[0]}'. Type 'help'.")
        args = tokens[1:]
        if name == "start":
            if args and len(args) != 4:
                raise CommandError("start expects 4 coordinates or none")
            values = [self.parse_int(t) for t in args]
            if values:
                self.validate_coordinates(values)
            return Command(name=name, arguments=values)
        if name == "tick":
            if not args:
                return Command(name=name, arguments=[1])
            if len(args) != 1:
                raise CommandError("tick expects at most one number")
            count = self.parse_int(args[0])
            if not 1 <= count <= TICK_MAX:
                raise CommandError(f"tick count must be 1-{TICK_MAX}")
            return Command(name=name, arguments=[count])
        if name == "save":
            return Command(name=name, text_args=args)
        if name in _NO_ARGUMENT_COMMANDS and args:
            raise CommandError(f"'{name}' takes no arguments")
        return Command(name=name)
