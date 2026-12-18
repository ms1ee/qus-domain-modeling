"""Command parsing, shortcut resolution and input validation."""

import logging
from typing import Callable, List, Optional, Tuple

import config

try:  # Enables line editing and up/down history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

SHORTCUTS = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "n": "start",
    "w": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
}


class InputManager:
    """Reads user commands and validates their arguments."""

    COORD_LABELS = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        """Create the input manager.

        Args:
            input_func: Callable used to read a line (injectable for testing).
        """
        self._input = input_func
        self.history: List[str] = []

    def read_command(self) -> Optional[Tuple[str, List[str]]]:
        """Read one command line.

        Returns:
            ``(command_name, arguments)`` with shortcuts resolved, or None for
            an empty line.
        """
        line = self._input("dispatch> ").strip()
        if not line:
            return None
        self.history.append(line)
        tokens = line.split()
        name = tokens[0].lower()
        name = SHORTCUTS.get(name, name)
        return name, tokens[1:]

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Raises:
            ValueError: With a descriptive message on any problem.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values: List[int] = []
        for label, token in zip(self.COORD_LABELS, tokens):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"{label} must be an integer, got '{token}'") from None
            if not 0 <= value <= config.MAP_SIZE:
                raise ValueError(f"{label} must be within 0..{config.MAP_SIZE}, got {value}")
            values.append(value)
        return values

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask for the four order coordinates."""
        line = self._input("restaurant_x restaurant_y customer_x customer_y> ")
        return self.parse_coordinates(line.strip().split())

    def parse_tick_count(self, tokens: List[str]) -> int:
        """Parse the optional count argument of the ``tick`` command.

        Raises:
            ValueError: If the count is not a positive integer within limits.
        """
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise ValueError(f"tick count must be an integer, got '{tokens[0]}'") from None
        if not 1 <= count <= config.MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {config.MAX_TICKS_PER_COMMAND}")
        return count
