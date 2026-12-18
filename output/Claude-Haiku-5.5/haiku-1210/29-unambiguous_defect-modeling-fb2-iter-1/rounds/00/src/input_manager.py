"""Command parsing, shortcut resolution, input validation and history."""

import logging
from typing import Callable, List, Optional, Sequence, Tuple

try:  # Enables line editing and up/down history on platforms that provide it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 800

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer coordinates, 0-800).
                       Prompts for the four values if none are given.
  status               Show system funds, tick and every rider's state.
  orders               Show all orders with distance, time and rider.
  riders               Show every rider status-change event.
  map                  Show the ASCII city map with riders and orders.
  tick [n]             Advance the simulation by n ticks (default 1).
  save [file]          Save the system state to JSON (default simulation_state.json).
  history              Show previously entered commands.
  help                 Show this help text.
  quit / exit          Leave the program.
Shortcuts: s, st, o, r, m, t, sv, h, ?, hist, q, x"""


class InputManager:
    """Reads and validates user commands."""

    def __init__(self, reader: Optional[Callable[[str], str]] = None) -> None:
        """Create the input manager.

        Args:
            reader: Function used to read a line (defaults to ``input``).
        """
        self._reader = reader or input
        self.command_history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read a raw line from the user without recording history."""
        return self._reader(prompt).strip()

    def read_command(self, prompt: str = "> ") -> str:
        """Read a command line and record it in the history.

        Args:
            prompt: Prompt string.

        Returns:
            The stripped command line (may be empty).
        """
        line = self.read_line(prompt)
        if line:
            self.command_history.append(line)
        return line

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple ``(command, args)``. The command is lower-cased and shortcuts
            are expanded. Empty input yields ``("", [])``.
        """
        parts = line.split()
        if not parts:
            return "", []
        command = parts[0].lower()
        command = SHORTCUTS.get(command, command)
        return command, parts[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Commas and whitespace may both be used as separators.

        Args:
            tokens: Tokens typed after the command.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: On wrong count, non-integer value, or out-of-range value.
        """
        text = " ".join(tokens).replace(",", " ")
        parts = text.split()
        if len(parts) != 4:
            raise ValueError(f"Expected 4 integers (restaurant x y, customer x y), got {len(parts)}")
        values: List[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(f"Coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}")
            values.append(value)
        return values

    @staticmethod
    def parse_positive_int(tokens: Sequence[str], default: int, maximum: int) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Arguments after the command.
            default: Value used when no argument is given.
            maximum: Upper bound (inclusive).

        Returns:
            The parsed integer.

        Raises:
            ValueError: If the argument is not an integer within bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise ValueError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= value <= maximum:
            raise ValueError(f"Value must be between 1 and {maximum}")
        return value
