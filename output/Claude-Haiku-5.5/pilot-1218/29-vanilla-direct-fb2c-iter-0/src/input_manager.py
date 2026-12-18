"""Command parsing, validation, history and shortcut handling."""

import logging
from typing import List, Optional, Tuple

try:  # enables arrow-key history on platforms that provide readline
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

from order_model import MAP_MAX, MAP_MIN

logger = logging.getLogger(__name__)

ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick", "wait": "tick",
    "save": "save",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

HELP_TEXT = """\
Commands (shortcut in parentheses):
  start (s) x1 y1 x2 y2   Create an order: restaurant (x1,y1), customer (x2,y2).
                          Coordinates are integers 0-800. With no arguments you
                          are prompted for them.
  status (st)             Show system funds, riders, their state and orders.
  orders (o)              Show all orders with time, distance and rider.
  riders (r)              Show every rider status change log entry.
  map (m)                 Show the ASCII map with riders and active orders.
  tick (t) [n]            Advance the simulation by n ticks (default 1).
  save [file]             Save state to JSON (default dispatch_state.json).
  history (hist)          Show the command history.
  !!                      Repeat the previous command.
  !n                      Repeat command number n from history.
  help (h, ?)             Show this help.
  quit (q, exit)          Exit the program.
"""


class InputError(Exception):
    """Raised for malformed or invalid user input."""


class InputManager:
    """Parse user commands and manage command history."""

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.history: List[str] = []

    def read_line(self, prompt: str) -> Optional[str]:
        """Read one line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The entered line, ``"quit"`` on Ctrl+C, or None on end of input.
        """
        try:
            return input(prompt)
        except EOFError:
            return None
        except KeyboardInterrupt:
            print()
            return "quit"

    def expand(self, line: str) -> str:
        """Resolve history shortcuts ``!!`` and ``!n``.

        Args:
            line: Raw input line.

        Returns:
            The command text to execute (stripped).

        Raises:
            InputError: If the history reference is invalid.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.history:
                raise InputError("no previous command in history")
            return self.history[-1]
        if stripped.startswith("!") and stripped[1:].isdigit():
            index = int(stripped[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"no history entry {index}")
            return self.history[index - 1]
        return stripped

    def add_history(self, line: str) -> None:
        """Record a executed command in the history list."""
        self.history.append(line)
        if len(self.history) > 500:
            del self.history[0]

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and arguments.

        Args:
            line: Command text (already expanded).

        Returns:
            Tuple ``(command, args)``.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            raise InputError("empty command")
        name = tokens[0].lower()
        if name not in ALIASES:
            raise InputError(f"unknown command '{tokens[0]}'. Type 'help'.")
        return ALIASES[name], tokens[1:]

    @staticmethod
    def parse_order_coordinates(tokens: List[str]) -> List[int]:
        """Validate the four coordinates of an order.

        Args:
            tokens: Four tokens: restaurant x and y, customer x and y.

        Returns:
            List of four integers.

        Raises:
            InputError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected four integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not MAP_MIN <= value <= MAP_MAX:
                raise InputError(
                    f"coordinate {value} is out of range {MAP_MIN}-{MAP_MAX}")
            values.append(value)
        return values

    @staticmethod
    def parse_positive_int(tokens: List[str], default: int,
                           maximum: int) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens.
            default: Value used when no token is given.
            maximum: Largest allowed value.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the value is not a positive integer within limits.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= value <= maximum:
            raise InputError(f"value must be between 1 and {maximum}")
        return value
