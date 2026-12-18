"""Command parsing, coordinate validation and command history."""

import logging

try:  # Enables line editing and up/down history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

import grid

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "n": "start",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

MAX_TICKS_PER_COMMAND = 10000


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads raw lines, parses commands and validates arguments.

    Args:
        reader: Callable used to read a line (defaults to ``input``).
    """

    def __init__(self, reader=input):
        """Store the line reader and create an empty command history."""
        self._reader = reader
        self.history = []

    def read_line(self, prompt="dispatch> "):
        """Read one line from the user, stripped, and record it in history.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            str: The stripped input line (possibly empty).
        """
        line = self._reader(prompt).strip()
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def parse(line):
        """Split a command line into a normalized command and its arguments.

        Commas are treated as separators, the command is lower-cased and
        shortcut keys are expanded.

        Args:
            line: Raw command text.

        Returns:
            tuple[str, list[str]]: Command name and argument tokens.
        """
        parts = line.replace(",", " ").split()
        if not parts:
            return "", []
        command = parts[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, parts[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinate tokens.

        Args:
            tokens: Sequence of string tokens.

        Returns:
            list[int]: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: If the count is wrong, a token is not an integer, or a
                value is outside 0-800.
        """
        if len(tokens) != 4:
            raise InputError(f"expected 4 integers, got {len(tokens)}")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not grid.is_valid_coordinate(value):
                raise InputError(f"{value} is outside the range 0-{grid.MAP_SIZE}")
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Ask the user repeatedly for four coordinates.

        Returns:
            list[int] or None: Validated coordinates, or None when the user
            enters a blank line to cancel.
        """
        print("Enter restaurant x y, then customer x y (0-800). Blank line cancels.")
        while True:
            line = self.read_line("coords> ")
            if not line:
                return None
            try:
                return self.parse_coordinates(line.replace(",", " ").split())
            except InputError as exc:
                print(f"Invalid input: {exc}. Please try again.")

    @staticmethod
    def parse_tick_count(tokens):
        """Parse the optional tick count argument of the ``tick`` command.

        Args:
            tokens: Argument tokens after the command.

        Returns:
            int: Number of ticks, default 1.

        Raises:
            InputError: If the value is not an integer in 1..10000.
        """
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise InputError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        return count
