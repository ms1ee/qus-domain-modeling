"""Command parsing, shortcut resolution, input validation and history."""

import logging
import re
from typing import List, Sequence, Tuple

logger = logging.getLogger(__name__)

MAP_MIN = 0
MAP_MAX = 800

COMMAND_HELP = {
    "start": "start [rx ry cx cy] - create an order (restaurant + customer coords 0-800), dispatch and run it",
    "status": "status - funds, rider count and each rider's position, state and orders",
    "orders": "orders - details of all orders (start time, locations, distance, time, rider)",
    "riders": "riders - every recorded rider status change (time, location, order)",
    "map": "map - ASCII map with riders, active orders and their routes",
    "tick": "tick [n] - advance the simulation by n ticks (default 1, max 1000)",
    "save": "save - write the current state to the JSON state file",
    "help": "help - show this list",
    "quit": "quit - save and exit",
    "exit": "exit - same as quit",
}

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputManager:
    """Parses user commands and validates their arguments."""

    def __init__(self) -> None:
        """Create the input manager with an empty command history."""
        self.history: List[str] = []
        self._readline = None

    def setup_history(self, length: int = 100) -> None:
        """Enable arrow-key command history when the readline module exists."""
        try:
            import readline  # noqa: F401  (standard library, optional)
        except ImportError:
            logger.info("readline not available; command history disabled")
            return
        import readline as rl
        rl.set_history_length(length)
        self._readline = rl

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line from the user.

        End-of-file is reported as the ``quit`` command so the loop exits cleanly.
        """
        try:
            line = input(prompt)
        except EOFError:
            return "quit"
        line = line.strip()
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a raw line into a canonical command name and arguments.

        Raises:
            ValueError: If the line is empty or the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            raise ValueError("empty command")
        head = tokens[0].lower()
        args = tokens[1:]
        name = SHORTCUTS.get(head, head)
        if name not in COMMAND_HELP:
            raise ValueError(f"unknown command '{head}'. Type 'help' for the command list")
        return name, args

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> Tuple[int, int, int, int]:
        """Parse and validate four integer coordinates in the range 0-800.

        Accepts space- or comma-separated values.

        Returns:
            (restaurant_x, restaurant_y, customer_x, customer_y)

        Raises:
            ValueError: On wrong count, non-integer text or out-of-range values.
        """
        parts: List[str] = []
        for raw in tokens:
            parts.extend(p for p in re.split(r"[\s,]+", raw) if p)
        if len(parts) != 4:
            raise ValueError(f"expected 4 integers (restaurant x y, customer x y), got {len(parts)}")
        values: List[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
            if not MAP_MIN <= value <= MAP_MAX:
                raise ValueError(f"{value} is out of range {MAP_MIN}-{MAP_MAX}")
            values.append(value)
        return values[0], values[1], values[2], values[3]

    @staticmethod
    def parse_tick_count(tokens: Sequence[str]) -> int:
        """Parse the optional tick count argument of the ``tick`` command."""
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise ValueError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        return count

    @staticmethod
    def help_text() -> str:
        """Return the multi-line help text."""
        lines = ["Available commands:"]
        lines.extend(f"  {text}" for text in COMMAND_HELP.values())
        lines.append("Shortcuts: s=start st=status o=orders r=riders m=map t=tick w=save h=help q=quit")
        return "\n".join(lines)
