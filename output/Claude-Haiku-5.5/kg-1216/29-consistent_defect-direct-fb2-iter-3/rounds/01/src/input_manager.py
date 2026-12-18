"""Command parsing, shortcut keys, command history and input validation."""

import logging

from order_model import INPUT_MAX, INPUT_MIN

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - not available on some platforms
    readline = None

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "1": "start", "start": "start",
    "2": "status", "status": "status",
    "3": "orders", "orders": "orders",
    "4": "riders", "riders": "riders",
    "5": "map", "map": "map",
    "t": "tick", "tick": "tick",
    "save": "save", "load": "load",
    "hist": "history", "history": "history",
    "h": "help", "help": "help", "?": "help",
    "q": "quit", "quit": "quit", "exit": "quit",
}

CANCEL_WORDS = ("cancel", "quit", "exit", "q")
COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


class InputManager:
    """Reads, parses and validates user commands."""

    def __init__(self, reader=None):
        """Create an input manager.

        Args:
            reader: Optional callable used to read a line (defaults to ``input``).
        """
        self._reader = reader or input
        self.history = []

    def _read_line(self, prompt):
        """Read one line; end-of-file or Ctrl-C is treated as ``quit``."""
        try:
            return self._reader(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return "quit"

    @staticmethod
    def parse_integer(token, label):
        """Parse an integer token and raise a clear error when invalid."""
        try:
            return int(token)
        except (TypeError, ValueError):
            raise ValueError(f"{label} must be an integer, got '{token}'")

    @staticmethod
    def validate_coordinate(value, label):
        """Check that a coordinate lies in the accepted 0-1000 range."""
        if not INPUT_MIN <= value <= INPUT_MAX:
            raise ValueError(
                f"{label} {value} is out of range {INPUT_MIN}-{INPUT_MAX}")
        return value

    def parse_coordinates(self, tokens):
        """Parse exactly four integer coordinates from command arguments.

        Returns:
            List ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: On wrong argument count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                "start needs 4 coordinates: restaurant_x restaurant_y "
                "customer_x customer_y")
        values = []
        for token, label in zip(tokens, COORDINATE_LABELS):
            value = self.parse_integer(token, label)
            values.append(self.validate_coordinate(value, label))
        return values

    def prompt_coordinates(self):
        """Interactively ask for the four coordinates.

        Returns:
            List of four validated integers, or None if the user cancelled.
        """
        values = []
        for label in COORDINATE_LABELS:
            while True:
                raw = self._read_line(
                    f"  {label} ({INPUT_MIN}-{INPUT_MAX}, 'cancel' to abort): ").strip()
                if raw.lower() in CANCEL_WORDS:
                    return None
                try:
                    value = self.parse_integer(raw, label)
                    values.append(self.validate_coordinate(value, label))
                    break
                except ValueError as exc:
                    print(f"  Invalid input: {exc}. Please try again.")
        return values

    def parse_command(self, raw):
        """Map a raw command line to ``(command_name, arguments)``.

        Returns:
            Tuple ``(name, args)`` or None for an empty line.

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = raw.split()
        if not tokens:
            return None
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            raise ValueError(f"unknown command '{tokens[0]}'. Type 'help' for commands.")
        return name, tokens[1:]

    def read_command(self, prompt="dispatch> "):
        """Read and parse one command.

        Supports ``!!`` (repeat last command) and ``!n`` (repeat command n from
        history).  Every accepted line is appended to the history.

        Returns:
            ``(name, args)`` tuple, or None for an empty line.
        """
        raw = self._read_line(prompt).strip()
        if not raw:
            return None
        if raw == "!!":
            if not self.history:
                raise ValueError("no previous command to repeat")
            raw = self.history[-1]
        elif raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"history entry {index} does not exist")
            raw = self.history[index - 1]
        self.history.append(raw)
        return self.parse_command(raw)
