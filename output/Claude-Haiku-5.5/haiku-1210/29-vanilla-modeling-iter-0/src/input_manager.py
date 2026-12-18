"""Command parsing, shortcut resolution, history and input validation."""

from __future__ import annotations

import logging
from typing import Callable, List, Optional, Tuple

from config import MAP_SIZE, MAX_PROMPT_ATTEMPTS

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "start": "start",
    "s": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "save": "save",
    "help": "help",
    "h": "help",
    "?": "help",
    "history": "history",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}


def parse_coordinates(text: str) -> List[int]:
    """Parse four integer coordinates from text.

    Accepts whitespace or comma separators.

    Args:
        text: Input text, e.g. ``"100 200 300 400"``.

    Returns:
        List of four integers in the range 0-MAP_SIZE.

    Raises:
        ValueError: If the count, type or range is invalid.
    """
    parts = text.replace(",", " ").split()
    if len(parts) != 4:
        raise ValueError(
            "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
        )
    values: List[int] = []
    for part in parts:
        try:
            value = int(part)
        except ValueError as exc:
            raise ValueError(f"'{part}' is not an integer") from exc
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"Coordinate {value} is out of range 0-{MAP_SIZE}")
        values.append(value)
    return values


class InputManager:
    """Reads and validates user commands.

    Attributes:
        command_history: Executed command lines, oldest first.
    """

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        """Create an input manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
            output_func: Function used to print messages.
        """
        self._input = input_func
        self._output = output_func
        self.command_history: List[str] = []

    def read_command(self) -> str:
        """Read a command line, expanding ``!!`` and ``!n`` history shortcuts.

        Returns:
            The command line to execute (may be empty).

        Raises:
            ValueError: If a history shortcut cannot be resolved.
        """
        raw = self._input("> ").strip()
        if raw == "!!":
            if not self.command_history:
                raise ValueError("No previous command in history.")
            raw = self.command_history[-1]
        elif raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.command_history):
                raise ValueError(f"No history entry {index}.")
            raw = self.command_history[index - 1]
        if raw:
            self.command_history.append(raw)
        return raw

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple of (canonical command name, argument list).

        Raises:
            ValueError: If the command is empty or unknown.
        """
        tokens = line.split()
        if not tokens:
            raise ValueError("Empty command.")
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
        return name, tokens[1:]

    def read_order_coordinates(self, args: List[str]) -> Optional[List[int]]:
        """Obtain restaurant and customer coordinates for an order.

        Uses inline arguments when given, otherwise prompts the user.

        Args:
            args: Arguments that followed the ``start`` command.

        Returns:
            Four integers, or None if the user cancelled with a blank line.

        Raises:
            ValueError: If inline arguments are invalid or prompts are exhausted.
        """
        if args:
            return parse_coordinates(" ".join(args))
        for _ in range(MAX_PROMPT_ATTEMPTS):
            text = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y (0-800, blank to cancel): "
            ).strip()
            if not text:
                return None
            try:
                return parse_coordinates(text)
            except ValueError as exc:
                self._output(f"Invalid input: {exc}")
        raise ValueError("Too many invalid coordinate entries; order cancelled.")
