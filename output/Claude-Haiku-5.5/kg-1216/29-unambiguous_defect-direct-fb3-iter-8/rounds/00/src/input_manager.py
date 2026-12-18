"""Command parsing, shortcut resolution, command history and input validation."""

import logging

import config

try:  # Enables arrow-key line editing and history where readline is available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    pass

logger = logging.getLogger(__name__)


class CommandError(Exception):
    """Raised when user input cannot be understood or is invalid."""


class InputManager:
    """Reads user input, resolves shortcuts and validates arguments."""

    COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
                "save", "history", "help", "quit", "exit")

    SHORTCUTS = {
        "a": "start",
        "s": "status",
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

    COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")

    def __init__(self, reader=None, history_limit=200):
        """Create the input manager.

        Args:
            reader: Callable taking a prompt and returning a line; defaults to
                the built-in ``input``.
            history_limit: Maximum number of commands kept in history.
        """
        self._reader = reader or input
        self._history = []
        self._history_limit = history_limit

    def read_line(self, prompt="dispatch> "):
        """Read one line of input from the user.

        Raises:
            EOFError: When input is closed.
        """
        return self._reader(prompt)

    def add_history(self, line):
        """Record a command line in the history."""
        self._history.append(line)
        overflow = len(self._history) - self._history_limit
        if overflow > 0:
            del self._history[:overflow]

    @property
    def history(self):
        """Return a copy of the command history list."""
        return list(self._history)

    @property
    def last_command(self):
        """Return the most recent command line, or None."""
        return self._history[-1] if self._history else None

    def parse_command(self, line):
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command text.

        Returns:
            Tuple ``(command_name, args)``, where args is a list of strings.

        Raises:
            CommandError: If the line is empty or the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            raise CommandError("empty command")
        word = tokens[0].lower()
        name = self.SHORTCUTS.get(word, word)
        if name not in self.COMMANDS:
            raise CommandError(
                f"unknown command '{tokens[0]}'. Type 'help' to list commands.")
        return name, tokens[1:]

    def parse_order_coordinates(self, tokens):
        """Validate the four order coordinates.

        Args:
            tokens: Either a string or a list of strings. Commas and spaces
                both act as separators.

        Returns:
            List of four integers ``[res_x, res_y, cus_x, cus_y]``.

        Raises:
            CommandError: On wrong count, non-integer input or out-of-range values.
        """
        if isinstance(tokens, str):
            tokens = [tokens]
        flat = []
        for token in tokens:
            flat.extend(str(token).replace(",", " ").split())
        if len(flat) != 4:
            raise CommandError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y "
                f"(got {len(flat)})")
        values = []
        for label, token in zip(self.COORD_LABELS, flat):
            try:
                value = int(token)
            except ValueError:
                raise CommandError(f"{label} '{token}' is not an integer")
            if not 0 <= value <= config.MAP_SIZE:
                raise CommandError(
                    f"{label} {value} is outside the valid range 0-{config.MAP_SIZE}")
            values.append(value)
        return values

    def parse_positive_int(self, tokens, default, maximum):
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument list; the first element is used if present.
            default: Value returned when no argument is supplied.
            maximum: Largest accepted value.

        Raises:
            CommandError: If the value is not an integer or out of bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise CommandError(f"'{tokens[0]}' is not an integer")
        if not 1 <= value <= maximum:
            raise CommandError(f"value must be between 1 and {maximum}")
        return value
