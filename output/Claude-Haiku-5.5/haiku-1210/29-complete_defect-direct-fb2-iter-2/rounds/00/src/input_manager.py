"""Command parsing, shortcut aliases, history and input validation."""

import logging

from config import MAP_SIZE
from order_model import parse_coordinate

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
    "history": "history",
    "hist": "history",
    "help": "help",
    "h": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}

COORDINATE_LABELS = (
    "Restaurant X",
    "Restaurant Y",
    "Customer X",
    "Customer Y",
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Place an order: restaurant x y, then customer x y (0-800).
  status               (st) Show funds, riders and active orders.
  orders               (o)  Show all orders with timing and rider details.
  riders               (r)  Show status-change logs for every rider.
  map                  (m)  Show the ASCII map with riders and orders.
  tick [n]             (t)  Advance simulated time by n ticks (default 1).
  history              (hist) Show command history.
  !!  / !n                  Repeat the last command / the n-th history entry.
  help                 (h, ?) Show this help.
  quit                 (q, exit) Save state and exit.
Tip: coordinates may be separated by spaces or commas; type 'cancel' while
entering coordinates to abort an order."""


class InputManager:
    """Reads, expands and parses user commands."""

    def __init__(self, reader=input, writer=print):
        """Create the input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
            writer: Callable used to print messages.
        """
        self._reader = reader
        self._writer = writer
        self.history = []

    def read_line(self, prompt=""):
        """Read a raw line from the user."""
        return self._reader(prompt)

    def next_command(self, prompt="> "):
        """Read and parse the next command.

        Supports ``!!`` (repeat last) and ``!n`` (repeat history entry n).

        Returns:
            ``None`` for an empty or rejected line, otherwise a tuple
            ``(name, args, raw)`` where ``name`` is the canonical command name
            or None when unknown.
        """
        raw = self.read_line(prompt).strip()
        if not raw:
            return None
        if raw == "!!":
            if not self.history:
                self._writer("No previous command to repeat.")
                return None
            raw = self.history[-1]
            self._writer(f"Repeating: {raw}")
        elif raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                self._writer(f"No history entry {index}.")
                return None
            raw = self.history[index - 1]
            self._writer(f"Repeating: {raw}")
        self._record(raw)
        name, args = self.parse(raw)
        return name, args, raw

    def _record(self, raw):
        """Append a command to the history, keeping the last 100 entries."""
        self.history.append(raw)
        if len(self.history) > 100:
            del self.history[0]

    @staticmethod
    def parse(raw):
        """Split a raw line into a canonical command name and arguments.

        Returns:
            Tuple ``(name, args)``; name is None for unknown commands.
        """
        tokens = raw.replace(",", " ").split()
        if not tokens:
            return None, []
        return COMMAND_ALIASES.get(tokens[0].lower()), tokens[1:]

    def read_coordinates(self, args):
        """Obtain the four order coordinates.

        Uses inline arguments when exactly four are supplied, otherwise prompts
        for each value with validation and retry.

        Args:
            args: Arguments that followed the ``start`` command.

        Returns:
            List of four ints ``[rx, ry, cx, cy]``, or None when cancelled or
            invalid inline input was given.
        """
        if args:
            if len(args) != 4:
                self._writer(f"Expected 4 coordinates but got {len(args)}. "
                             "Usage: start rx ry cx cy")
                return None
            try:
                return [parse_coordinate(token) for token in args]
            except (TypeError, ValueError) as exc:
                self._writer(f"Invalid coordinate: {exc}")
                return None

        values = []
        for label in COORDINATE_LABELS:
            while True:
                text = self.read_line(f"{label} (0-{MAP_SIZE}, or 'cancel'): ").strip()
                if text.lower() == "cancel":
                    return None
                try:
                    values.append(parse_coordinate(text))
                    break
                except (TypeError, ValueError) as exc:
                    self._writer(f"Invalid {label}: {exc}. Please try again.")
        return values

    @staticmethod
    def help_text():
        """Return the help message."""
        return HELP_TEXT
