"""Command parsing, shortcut resolution, history and input validation."""

import logging

try:  # Optional: enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

from path_planner import MAP_SIZE

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history", "h": "history",
    "help": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x,y then customer x,y, 0-800).
                       Prompts for the four integers when none are given.
  status (st)          Show funds, tick, and every rider's state and orders.
  orders (o)           Show all orders with time, distance and rider.
  riders (r)           Show the status-change log of every rider.
  map (m)              Show the ASCII map with riders and active orders.
  tick (t) [n]         Advance the simulation by n ticks (default 1).
  history (h)          Show command history. Use !n to rerun entry n.
  help (?)             Show this help.
  quit (q, exit)       Save state and exit."""


class InputManager:
    """Reads and validates user commands.

    Args:
        reader: Callable used to read a line of input (defaults to ``input``).
            Injecting a callable makes the class easy to test.
    """

    def __init__(self, reader=input):
        self._reader = reader
        self.history = []

    def read_command(self, prompt="> "):
        """Read one command line and resolve it to a canonical name.

        Args:
            prompt: Prompt shown to the user.

        Returns:
            Tuple ``(command, args)``. ``command`` is ``"unknown"`` for
            unrecognised input and ``""`` for an empty line.

        Raises:
            ValueError: When a ``!n`` history reference is invalid.
        """
        raw = self._reader(prompt).strip()
        if raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"No history entry {index}")
            raw = self.history[index - 1]
            logger.debug("Recalled history entry %d: %s", index, raw)
        if not raw:
            return "", []
        self.history.append(raw)
        parts = raw.split()
        command = COMMAND_ALIASES.get(parts[0].lower(), "unknown")
        return command, parts[1:]

    def read_line(self, prompt):
        """Read a raw line of input (used for interactive prompts)."""
        return self._reader(prompt).strip()

    def parse_coordinates(self, tokens):
        """Parse four integer coordinates from command tokens.

        Accepts whitespace or comma separators and optional square brackets,
        e.g. ``100 200 300 400`` or ``[100,200,300,400]``.

        Args:
            tokens: List of string tokens.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: On wrong count, non-integer text or out-of-range values.
        """
        text = " ".join(tokens)
        for char in ",[]":
            text = text.replace(char, " ")
        parts = text.split()
        if len(parts) != 4:
            raise ValueError("Expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
        values = []
        for part in parts:
            try:
                values.append(int(part))
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
        self.validate_coordinates(values)
        return values

    @staticmethod
    def validate_coordinates(values):
        """Ensure every coordinate lies within the 0-800 map range.

        Raises:
            ValueError: If any coordinate is outside the range.
        """
        for value in values:
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"Coordinate {value} is outside the 0-{MAP_SIZE} range")
