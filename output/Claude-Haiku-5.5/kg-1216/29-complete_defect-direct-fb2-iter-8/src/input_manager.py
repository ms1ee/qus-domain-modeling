"""Command parsing, shortcut resolution, history and input validation."""

from __future__ import annotations

import logging
from typing import Callable

from grid import validate_coord

try:  # readline gives arrow-key history on supported platforms
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None  # type: ignore[assignment]

LOGGER = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "tick": "tick", "t": "tick",
    "map": "map", "m": "map",
    "save": "save", "w": "save",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORD_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (restaurant x/y, customer x/y, 0-800)
  status [st]              Show funds, riders and their orders
  orders [o]               Show all orders with times and assignments
  riders [r]               Show every recorded rider status change
  tick [n] [t]             Advance the simulation by n ticks (default 1)
  map [m]                  Show the ASCII map with riders and active orders
  save [path] [w]          Save parameters, riders and orders to JSON
  history [hist]           List previously entered commands
  !! / !n                  Repeat the last command / command number n
  help [h, ?]              Show this help
  quit [q, exit]           Exit the program"""


class InputManager:
    """Reads user input, resolves commands and validates arguments.

    Attributes:
        history: Every command accepted so far, oldest first.
    """

    def __init__(self, reader: Callable[[str], str] | None = None) -> None:
        """Create an input manager.

        Args:
            reader: Function used to read a line (defaults to ``input``).
                Injectable for testing.
        """
        self._reader = reader or input
        self.history: list[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one line from the user and strip surrounding whitespace."""
        return self._reader(prompt).strip()

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read a raw command line."""
        return self.read_line(prompt)

    def expand_history(self, line: str) -> str:
        """Expand ``!!`` and ``!n`` shortcuts into previously entered commands.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.history:
                raise ValueError("no previous command to repeat")
            return self.history[-1]
        if stripped.startswith("!") and stripped[1:].isdigit():
            index = int(stripped[1:])
            if 1 <= index <= len(self.history):
                return self.history[index - 1]
            raise ValueError(f"no history entry numbered {index}")
        return stripped

    def parse(self, line: str) -> tuple[str, list[str]]:
        """Parse a command line into a canonical command name and arguments.

        Args:
            line: Raw user input.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            ValueError: If the command is unknown or history expansion fails.
        """
        expanded = self.expand_history(line)
        tokens = expanded.split()
        if not tokens:
            raise ValueError("empty command")
        self._remember(expanded)
        name = tokens[0].lower()
        command = COMMAND_ALIASES.get(name)
        if command is None:
            raise ValueError(
                f"unknown command '{name}'. Type 'help' for the command list."
            )
        return command, tokens[1:]

    def _remember(self, line: str) -> None:
        """Store a command in history and in readline when available."""
        self.history.append(line)
        if readline is not None:
            try:
                readline.add_history(line)
            except Exception:  # noqa: BLE001 - history is optional
                LOGGER.debug("readline history unavailable")

    @staticmethod
    def parse_coordinates(tokens: list[str]) -> list[int]:
        """Convert four tokens into validated integer coordinates.

        Args:
            tokens: Textual tokens ``[rx, ry, cx, cy]``.

        Returns:
            List of four integers in range 0-800.

        Raises:
            ValueError: If a token is not an integer or is out of range.
        """
        if len(tokens) != 4:
            raise ValueError("expected exactly 4 integers: restaurant_x restaurant_y customer_x customer_y")
        values: list[int] = []
        for name, token in zip(COORD_NAMES, tokens):
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"{name} must be an integer, got '{token}'") from None
            values.append(validate_coord(value, name))
        return values

    @staticmethod
    def parse_positive_int(tokens: list[str], default: int, low: int, high: int) -> int:
        """Parse an optional integer argument bounded to ``[low, high]``.

        Args:
            tokens: Command arguments.
            default: Value used when no argument is given.
            low: Minimum accepted value.
            high: Maximum accepted value.

        Returns:
            The parsed integer.

        Raises:
            ValueError: If the argument is invalid or out of bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise ValueError(f"expected an integer, got '{tokens[0]}'") from None
        if not low <= value <= high:
            raise ValueError(f"value must be between {low} and {high}")
        return value
