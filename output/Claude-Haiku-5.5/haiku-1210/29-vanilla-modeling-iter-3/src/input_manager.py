"""Command-line parsing, validation, aliases and history."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from grid_map import MAP_SIZE

COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
            "check", "save", "history", "help", "quit", "exit")

ALIASES: Dict[str, str] = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "n": "start",
    "c": "check",
    "w": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

# Allowed argument counts per command (min, max). Commands not listed take none.
ARG_LIMITS: Dict[str, Tuple[int, int]] = {
    "start": (0, 4),
    "tick": (0, 1),
}

MAX_TICKS = 1000


class InputError(ValueError):
    """Raised when a user command is malformed or invalid."""


@dataclass
class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name (e.g. ``"start"``).
        arguments: Integer arguments supplied on the same line.
    """

    name: str
    arguments: List[int] = field(default_factory=list)


class InputManager:
    """Parses raw text lines into :class:`Command` objects."""

    def __init__(self) -> None:
        """Create an input manager with an empty command history."""
        self.command_history: List[str] = []

    @staticmethod
    def parse_integers(tokens: Sequence[str]) -> List[int]:
        """Convert text tokens into integers.

        Raises:
            InputError: If a token is not an integer.
        """
        values: List[int] = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
        return values

    @staticmethod
    def validate_coordinates(values: Sequence[int]) -> List[int]:
        """Validate the four order coordinates.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The validated list of integers.

        Raises:
            InputError: If the count is wrong or a value is out of range.
        """
        names = ("restaurant x", "restaurant y", "customer x", "customer y")
        if len(values) != 4:
            raise InputError(f"Expected 4 coordinates, got {len(values)}")
        for name, value in zip(names, values):
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"{name} must be in range 0-{MAP_SIZE}, got {value}")
        return [int(v) for v in values]

    def parse(self, line: str) -> Optional[Command]:
        """Parse one line of user input.

        Supports shortcut keys (see ``ALIASES``) and ``!!`` to repeat the
        previous command.

        Args:
            line: Raw text entered by the user.

        Returns:
            A :class:`Command`, or ``None`` for a blank line.

        Raises:
            InputError: If the command is unknown or its arguments are invalid.
        """
        text = (line or "").strip()
        if not text:
            return None
        if text == "!!":
            if not self.command_history:
                raise InputError("No previous command to repeat")
            text = self.command_history[-1]
        tokens = text.split()
        word = tokens[0].lower()
        name = ALIASES.get(word, word)
        if name not in COMMANDS:
            raise InputError(f"Unknown command '{tokens[0]}'. Type 'help' for a list of commands")

        args: List[int] = []
        if name in ARG_LIMITS:
            low, high = ARG_LIMITS[name]
            args = self.parse_integers(tokens[1:])
            if not low <= len(args) <= high:
                if name == "start" and len(args) == 0:
                    pass
                elif name == "start":
                    raise InputError("start expects 0 or 4 integers: "
                                     "restaurant_x restaurant_y customer_x customer_y")
                else:
                    raise InputError(f"{name} expects at most {high} integer argument(s)")
            if name == "start" and len(args) not in (0, 4):
                raise InputError("start expects 0 or 4 integers: "
                                 "restaurant_x restaurant_y customer_x customer_y")
            if name == "tick" and args and not 1 <= args[0] <= MAX_TICKS:
                raise InputError(f"tick count must be between 1 and {MAX_TICKS}")
        elif len(tokens) > 1:
            raise InputError(f"'{name}' takes no arguments")

        self.command_history.append(text)
        return Command(name=name, arguments=args)
