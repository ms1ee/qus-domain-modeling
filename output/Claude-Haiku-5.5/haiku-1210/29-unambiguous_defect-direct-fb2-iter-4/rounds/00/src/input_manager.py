"""Command parsing, history handling and input validation."""

import logging

from config import PARAMS

try:  # readline gives arrow-key history where available
    import readline as _readline
except ImportError:  # pragma: no cover - platform dependent
    _readline = None

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "start": "start", "s": "start", "order": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "tick": "tick", "t": "tick",
    "run": "run",
    "map": "map", "m": "map",
    "save": "save",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORDINATE_LABELS = ("restaurant_x", "restaurant_y",
                     "customer_x", "customer_y")


class InputError(ValueError):
    """Raised when user input fails format or range validation."""


class InputManager:
    """Reads commands, keeps history and validates coordinate input.

    Args:
        reader: Callable used to read a line (defaults to ``input``).
    """

    def __init__(self, reader=input):
        self._reader = reader
        self.history = []

    def read_command(self, prompt="dispatch> "):
        """Read one line from the user.

        Returns:
            The stripped line, or ``"quit"`` on end of input or interrupt.
        """
        try:
            line = self._reader(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return "quit"
        return line.strip()

    def record(self, line):
        """Store a command in history and in readline if available."""
        self.history.append(line)
        if _readline is not None:
            try:
                _readline.add_history(line)
            except Exception:  # history is a convenience only
                logger.debug("readline history unavailable")

    @staticmethod
    def split(line):
        """Split a command line into a lower-case name and arguments."""
        parts = line.split()
        if not parts:
            return "", []
        return parts[0].lower(), parts[1:]

    @staticmethod
    def resolve(name):
        """Map a command name or shortcut to its canonical command.

        Returns:
            Canonical command name or None if unknown.
        """
        return COMMAND_ALIASES.get(name.lower())

    @staticmethod
    def parse_int(token, name, low, high):
        """Parse an integer token and check its range.

        Raises:
            InputError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except (TypeError, ValueError):
            raise InputError(f"{name} must be an integer, got {token!r}")
        if value < low or value > high:
            raise InputError(
                f"{name} must be between {low} and {high}, got {value}")
        return value

    @staticmethod
    def parse_integers(tokens):
        """Parse exactly four integer tokens for an order.

        Raises:
            InputError: On wrong count or non-integer values.
        """
        if len(tokens) != 4:
            raise InputError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for token, label in zip(tokens, COORDINATE_LABELS):
            try:
                values.append(int(token))
            except (TypeError, ValueError):
                raise InputError(f"{label} must be an integer, got {token!r}")
        return values

    @staticmethod
    def validate_coordinates(values):
        """Check that every coordinate lies within the map.

        Returns:
            The same list of integers.

        Raises:
            InputError: If any coordinate is outside 0..map_size.
        """
        size = PARAMS["map_size"]
        for value, label in zip(values, COORDINATE_LABELS):
            if value < 0 or value > size:
                raise InputError(
                    f"{label} must be between 0 and {size}, got {value}")
        return list(values)
