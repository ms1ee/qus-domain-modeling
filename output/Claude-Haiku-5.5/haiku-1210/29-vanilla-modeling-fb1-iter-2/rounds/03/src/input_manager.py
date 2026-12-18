"""Command parsing, shortcut resolution, and input validation."""
from __future__ import annotations

import logging
from typing import List, Tuple

try:  # Enables line editing and history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - e.g. Windows
    readline = None

LOG = logging.getLogger("dispatch.input")

COORD_MIN = 0
COORD_MAX = 800

COMMANDS = {"start", "status", "orders", "riders", "map", "help", "save", "quit", "exit"}

ALIASES = {
    "a": "start",
    "t": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "h": "help",
    "?": "help",
    "w": "save",
    "q": "quit",
}


class InputManager:
    """Reads and validates user commands.

    Attributes:
        command_history: Every non-empty command entered, in order.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.command_history: List[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read one line of input, resolving the '!!' repeat shortcut.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            The stripped command line (may be empty).

        Raises:
            ValueError: If '!!' is used with an empty history.
        """
        raw = input(prompt).strip()
        if raw == "!!":
            if not self.command_history:
                raise ValueError("No previous command to repeat.")
            raw = self.command_history[-1]
            print(f"Repeating: {raw}")
        if raw:
            self.command_history.append(raw)
        return raw

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple of (command name, argument tokens).

        Raises:
            ValueError: If the command is empty or unknown.
        """
        tokens = line.split()
        if not tokens:
            raise ValueError("Empty command.")
        name = tokens[0].lower()
        args = tokens[1:]
        name = ALIASES.get(name, name)
        if name not in COMMANDS:
            raise ValueError(
                f"Unknown command '{tokens[0]}'. Type 'help' for a list of commands."
            )
        if name == "exit":
            name = "quit"
        return name, args

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Four string tokens:
                restaurant_x restaurant_y customer_x customer_y.

        Returns:
            List of four integers.

        Raises:
            ValueError: If the count, type, or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y."
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer.") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"Coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}."
                )
            values.append(value)
        return values
