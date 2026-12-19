"""Command parsing, shortcut resolution, history and input validation."""

import importlib
import logging
from typing import Callable, List, Tuple

logger = logging.getLogger("dispatch.input")

COORD_MIN = 0
COORD_MAX = 800
MAX_HISTORY = 500

COMMANDS = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "history": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputManager:
    """Parses user commands and validates coordinate input.

    Attributes:
        command_history: Raw command lines entered by the user.
    """

    def __init__(self) -> None:
        self.command_history: List[str] = []

    def record(self, line: str) -> None:
        """Append a command line to the history (bounded in size)."""
        self.command_history.append(line.strip())
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[: len(self.command_history) - MAX_HISTORY]

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and its arguments.

        Args:
            line: Raw user input.

        Returns:
            A tuple (command, arguments). Empty input yields ("", []).

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        key = tokens[0].lower()
        command = COMMANDS.get(key)
        if command is None:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Tokens may be separated by spaces or commas.

        Args:
            tokens: Raw coordinate tokens.

        Returns:
            [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        raw: List[str] = []
        for token in tokens:
            raw.extend(token.replace(",", " ").split())
        if len(raw) != 4:
            raise ValueError("Expected 4 coordinates: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values: List[int] = []
        for text in raw:
            try:
                value = int(text)
            except ValueError:
                raise ValueError(f"'{text}' is not an integer coordinate") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(f"Coordinate {value} is out of range "
                                 f"{COORD_MIN}-{COORD_MAX}")
            values.append(value)
        return values

    def read_coordinates(self, reader: Callable[[str], str]) -> List[int]:
        """Prompt for and validate the four order coordinates.

        Args:
            reader: Callable used to read a line (normally ``input``).

        Returns:
            Validated coordinates.
        """
        line = reader("Enter restaurant_x restaurant_y customer_x customer_y: ")
        return self.parse_coordinates([line])

    @staticmethod
    def enable_readline() -> bool:
        """Enable line editing and up/down history when readline is available.

        Returns:
            True when readline was loaded.
        """
        try:
            importlib.import_module("readline")
        except ImportError:
            logger.debug("readline not available; history shortcuts disabled")
            return False
        return True
