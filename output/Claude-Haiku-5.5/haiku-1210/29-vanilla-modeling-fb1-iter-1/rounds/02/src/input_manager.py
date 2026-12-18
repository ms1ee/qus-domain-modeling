"""Command parsing, coordinate validation and command history."""

import logging
import re
from typing import Callable, List, Tuple

from grid import MAP_SIZE

try:  # Enables arrow-key line editing and history where available.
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
    "tick": "tick", "t": "tick", "next": "tick", "n": "tick",
    "save": "save",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputManager:
    """Reads, parses and validates user commands."""

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        """Create an input manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
        """
        self.command_history: List[str] = []
        self._input = input_func

    def read_line(self, prompt: str = "") -> str:
        """Read a raw line from the user and strip whitespace."""
        return self._input(prompt).strip()

    def read_command(self, prompt: str = "> ") -> str:
        """Read a command line, supporting ``!!`` to repeat the last one.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The command line that should be executed (may be empty).

        Raises:
            ValueError: If ``!!`` is used without any previous command.
        """
        line = self.read_line(prompt)
        if line == "!!":
            if not self.command_history:
                raise ValueError("No previous command to repeat.")
            line = self.command_history[-1]
            print(f"Repeating: {line}")
        if line:
            self.command_history.append(line)
        return line

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and arguments.

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            raise ValueError(
                f"Unknown command '{tokens[0]}'. Type 'help' for commands."
            )
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Accepts whitespace or comma separators.

        Args:
            tokens: Argument tokens following the ``start`` command.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        parts: List[str] = []
        for token in tokens:
            parts.extend(p for p in re.split(r"[\s,]+", token) if p)
        if len(parts) != 4:
            raise ValueError(
                "Expected 4 coordinates: restaurant_x restaurant_y "
                f"customer_x customer_y (got {len(parts)})."
            )
        values: List[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer.") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"Coordinate {value} is out of range 0-{MAP_SIZE}."
                )
            values.append(value)
        return values
