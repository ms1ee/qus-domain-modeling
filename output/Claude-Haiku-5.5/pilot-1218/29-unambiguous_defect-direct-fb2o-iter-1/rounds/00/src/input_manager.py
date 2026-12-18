"""Command parsing, shortcut aliases, input validation and command history."""

import logging
import re
from typing import List, Optional, Tuple

from path_planner import MAP_SIZE

COORD_MIN = 0
COORD_MAX = MAP_SIZE

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "exit": "quit",
    "x": "quit",
}

logger = logging.getLogger(__name__)


class InputManager:
    """Parses user input and keeps the command history."""

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.history: List[str] = []

    def parse_command(self, line: str) -> Tuple[Optional[str], List[str]]:
        """Split a raw input line into a normalised command and arguments.

        Args:
            line: Raw text typed by the user.

        Returns:
            ``(command, args)``; ``command`` is None for a blank line.
        """
        parts = line.strip().split()
        if not parts:
            return None, []
        command = parts[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, parts[1:]

    def parse_coordinates(self, text: str) -> List[int]:
        """Parse four integer coordinates separated by spaces or commas.

        Args:
            text: Text such as ``"100 200 300 400"``.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count, type or range of the values is invalid.
        """
        tokens = [tok for tok in re.split(r"[\s,]+", text.strip()) if tok]
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant_x restaurant_y "
                f"customer_x customer_y), got {len(tokens)}")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer")
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"coordinate {value} is outside the range "
                    f"{COORD_MIN}-{COORD_MAX}")
            values.append(value)
        return values

    def parse_tick_count(self, args: List[str]) -> int:
        """Parse the optional tick count argument of the ``tick`` command.

        Args:
            args: Command arguments.

        Returns:
            Number of ticks to run (default 1).

        Raises:
            ValueError: If the argument is not a positive integer up to 1000.
        """
        if not args:
            return 1
        try:
            count = int(args[0])
        except ValueError:
            raise ValueError(f"'{args[0]}' is not an integer")
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        return count

    def record(self, line: str) -> None:
        """Store a command line in the history.

        Args:
            line: The raw command line.
        """
        if line.strip():
            self.history.append(line.strip())
            logger.debug("Command recorded: %s", line.strip())

    @staticmethod
    def enable_line_editing() -> bool:
        """Enable readline-based editing and up/down history if available.

        Returns:
            True if readline was loaded, False otherwise.
        """
        try:
            import readline  # noqa: F401 - side effect enables history keys
            return True
        except ImportError:
            return False
