"""Command parsing, shortcut resolution, history and input validation."""

import logging

import config

try:  # Optional: enables line editing and command history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)


class InputError(ValueError):
    """Raised for invalid user input; the message is shown to the user."""


COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "load": "load",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORD_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]


class InputManager:
    """Reads and validates user commands and order coordinates."""

    def __init__(self):
        """Create the input manager and enable readline history if present."""
        self.history = []
        if readline is not None:
            try:
                readline.set_history_length(200)
            except (AttributeError, OSError):  # pragma: no cover
                pass

    def read_line(self, prompt):
        """Read one line from the user, recording it in the history.

        Raises:
            EOFError: When input is closed.
        """
        line = input(prompt).strip()
        if line:
            self.history.append(line)
        return line

    def parse(self, line):
        """Split a command line into (command, arguments).

        Returns:
            (command_name, [args...]); (None, []) for blank input.

        Raises:
            InputError: If the command is unknown.
        """
        parts = line.split()
        if not parts:
            return None, []
        word = parts[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            raise InputError(f"unknown command '{word}'. Type 'help' for a list.")
        return command, parts[1:]

    @staticmethod
    def parse_coordinate(text, label):
        """Convert ``text`` to an integer coordinate in the accepted range.

        Raises:
            InputError: If the text is not an integer or is out of range.
        """
        try:
            value = int(str(text).strip())
        except ValueError:
            raise InputError(f"{label} must be an integer, got '{text}'") from None
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise InputError(
                f"{label} {value} is out of range "
                f"({config.COORD_MIN}-{config.COORD_MAX})")
        return value

    def validate_coordinates(self, tokens):
        """Validate exactly four coordinate tokens.

        Returns:
            List of four integers [rest_x, rest_y, cust_x, cust_y].

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected 4 coordinates: restaurant_x restaurant_y "
                "customer_x customer_y")
        return [self.parse_coordinate(t, label)
                for t, label in zip(tokens, COORD_LABELS)]

    def read_order_coordinates(self, tokens):
        """Return order coordinates from arguments or interactive prompts.

        If ``tokens`` is empty the user is prompted for each value (re-asking
        on invalid input). Entering 'cancel' aborts the order.

        Raises:
            InputError: If the user cancels or arguments are invalid.
        """
        if tokens:
            return self.validate_coordinates(tokens)
        values = []
        for label in COORD_LABELS:
            while True:
                raw = self.read_line(f"  {label} (0-1000, 'cancel' to abort): ")
                if raw.lower() in ("cancel", "c"):
                    raise InputError("order entry cancelled")
                try:
                    values.append(self.parse_coordinate(raw, label))
                    break
                except InputError as exc:
                    print(f"    {exc}. Try again.")
        return values
