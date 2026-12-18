"""Command parsing, shortcut resolution, and input validation."""

import logging

from order_model import COORD_MAX, COORD_MIN

logger = logging.getLogger(__name__)

MAX_TICKS_PER_COMMAND = 1000


class InputError(ValueError):
    """Raised for malformed or invalid user input."""


class InputManager:
    """Reads and validates command-line input and keeps command history.

    Attributes:
        ALIASES: Mapping from typed command or shortcut to canonical name.
    """

    ALIASES = {
        "start": "start", "s": "start",
        "status": "status", "st": "status",
        "orders": "orders", "o": "orders",
        "riders": "riders", "r": "riders",
        "map": "map", "m": "map",
        "tick": "tick", "t": "tick",
        "save": "save",
        "history": "history", "h": "history",
        "help": "help", "?": "help",
        "quit": "quit", "exit": "quit", "q": "quit",
    }

    def __init__(self, input_func=input):
        """Create the input manager.

        Args:
            input_func: Callable used to read a line, for testing and piping.
        """
        self._input = input_func
        self._history = []
        self._readline = None
        self._setup_readline()

    def _setup_readline(self):
        """Enable line editing and up/down history when readline exists."""
        try:
            import readline  # noqa: F401  (standard library, optional)
        except ImportError:
            return
        self._readline = readline
        readline.set_history_length(200)

    def read_line(self, prompt="dispatch> "):
        """Read one line, strip it, and record it in the history.

        Returns:
            The stripped input line, which may be empty.
        """
        line = self._input(prompt).strip()
        if line:
            self._history.append(line)
        return line

    def history(self):
        """Return a copy of the command history."""
        return list(self._history)

    def parse(self, line):
        """Split a line into a canonical command name and arguments.

        Args:
            line: Raw user input.

        Returns:
            Tuple ``(command_name, args)``.

        Raises:
            InputError: If the command is unknown.
        """
        parts = line.split()
        if not parts:
            return None, []
        name = self.ALIASES.get(parts[0].lower())
        if name is None:
            raise InputError(f"unknown command '{parts[0]}'. Type 'help' for a list of commands.")
        return name, parts[1:]

    def prompt_coordinates(self):
        """Prompt for four coordinates and return them as tokens."""
        line = self.read_line("Enter restaurant_x restaurant_y customer_x customer_y: ")
        return line.split()

    @staticmethod
    def parse_int(token, label):
        """Convert ``token`` to an int, raising InputError if it is not one."""
        try:
            return int(token)
        except (TypeError, ValueError):
            raise InputError(f"{label} must be an integer, got '{token}'")

    @classmethod
    def parse_coordinates(cls, tokens):
        """Validate four coordinate tokens.

        Args:
            tokens: Sequence of four strings:
                restaurant_x, restaurant_y, customer_x, customer_y.

        Returns:
            List of four ints.

        Raises:
            InputError: On wrong count, non-integer value, or out-of-range value.
        """
        tokens = list(tokens)
        labels = ["restaurant_x", "restaurant_y", "customer_x", "customer_y"]
        if len(tokens) != 4:
            raise InputError(
                "expected 4 integer coordinates: restaurant_x restaurant_y "
                f"customer_x customer_y (got {len(tokens)})"
            )
        values = []
        for token, label in zip(tokens, labels):
            value = cls.parse_int(token, label)
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(f"{label} must be in range {COORD_MIN}-{COORD_MAX}, got {value}")
            values.append(value)
        return values

    @classmethod
    def parse_tick_count(cls, tokens):
        """Parse the optional tick count argument of the ``tick`` command.

        Returns:
            An int in 1..MAX_TICKS_PER_COMMAND. Defaults to 1.
        """
        tokens = list(tokens)
        if not tokens:
            return 1
        if len(tokens) > 1:
            raise InputError("tick accepts at most one argument: tick [count]")
        count = cls.parse_int(tokens[0], "tick count")
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise InputError(f"tick count must be in range 1-{MAX_TICKS_PER_COMMAND}")
        return count
