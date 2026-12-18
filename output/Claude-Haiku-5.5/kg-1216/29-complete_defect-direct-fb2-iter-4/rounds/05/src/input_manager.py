"""Command parsing, input validation and command history."""

import logging
from typing import List, Optional, Tuple

from order_model import validate_coordinate

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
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
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit", "x": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order: restaurant x y, then customer x y (0-800).
                       Shortcut: s
  status               Show funds, riders and their orders.            Shortcut: st
  orders               Show details of every order.                    Shortcut: o
  riders               Show every recorded rider status change.        Shortcut: r
  map                  Show the 8x8 ASCII map.                         Shortcut: m
  tick [n]             Advance the simulation by n ticks (default 1).  Shortcut: t
  history              Show recent commands.                           Shortcut: hist
  !!                   Repeat the previous command.
  help                 Show this help.                                 Shortcut: h
  quit / exit          Save state and leave the program.               Shortcut: q
"""

LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


class InputManager:
    """Reads user input, parses commands and keeps command history.

    Attributes:
        history: Previously entered command lines (oldest first).
        max_history: Maximum number of retained history entries.
    """

    def __init__(self, max_history: int = 100) -> None:
        """Create an input manager with an empty history."""
        self.history: List[str] = []
        self.max_history = max_history

    def read_line(self, prompt: str = "> ") -> Optional[str]:
        """Read one line from standard input.

        ``!!`` is expanded to the previous command. Returns None on end of
        input so that the caller can exit gracefully.
        """
        try:
            line = input(prompt)
        except EOFError:
            return None
        line = line.strip()
        if line == "!!":
            if not self.history:
                raise ValueError("No previous command to repeat.")
            line = self.history[-1]
            print(f"Repeating: {line}")
        if line:
            self._remember(line)
        return line

    def _remember(self, line: str) -> None:
        """Store a command line in the bounded history list."""
        self.history.append(line)
        if len(self.history) > self.max_history:
            del self.history[:len(self.history) - self.max_history]

    def get_history(self, limit: Optional[int] = None) -> List[str]:
        """Return the most recent ``limit`` history entries."""
        if limit is None:
            return list(self.history)
        return self.history[-limit:]

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        command = COMMAND_ALIASES.get(name)
        if command is None:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
        return command, tokens[1:]

    @staticmethod
    def parse_integer(token: str, label: str) -> int:
        """Parse ``token`` as an integer.

        Raises:
            ValueError: If the token is not an integer literal.
        """
        try:
            return int(token)
        except (TypeError, ValueError):
            raise ValueError(f"{label} must be an integer, got '{token}'")

    @classmethod
    def parse_coordinates(cls, tokens: List[str]) -> List[int]:
        """Parse and validate four coordinates.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The four validated integers.

        Raises:
            ValueError: On a wrong count, a non-integer or an out-of-range value.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"Expected 4 integers (restaurant x y, customer x y), got {len(tokens)}")
        values = []
        for token, label in zip(tokens, LABELS):
            value = cls.parse_integer(token, label)
            validate_coordinate(value, label)
            values.append(value)
        return values
