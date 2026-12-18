"""Command parsing, input validation, shortcut keys, and command history."""

import logging

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history", "h": "history",
    "save": "save",
    "load": "load",
    "help": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputManager:
    """Reads and validates user commands and maintains command history."""

    MIN_COORD = 0
    MAX_COORD = 1000

    def __init__(self, input_func=input, max_history=100):
        """Create an input manager.

        Args:
            input_func: Callable used to read a line (injectable for tests).
            max_history: Maximum number of commands kept in history.
        """
        self._input = input_func
        self.max_history = max_history
        self.history = []

    def read_command(self, prompt="> "):
        """Read one line from the user.

        ``!!`` repeats the previous command.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            The stripped command line (may be empty).

        Raises:
            EOFError: If input is closed.
            InputError: If ``!!`` is used with no history.
        """
        line = self._input(prompt).strip()
        if line == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            line = self.history[-1]
        if line:
            self._record(line)
        return line

    def _record(self, line):
        self.history.append(line)
        if len(self.history) > self.max_history:
            del self.history[0]

    def history_lines(self):
        """Return the command history as numbered strings."""
        return [f"{i:>3}  {cmd}" for i, cmd in enumerate(self.history, 1)]

    def parse(self, line):
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command text.

        Returns:
            Tuple ``(command, args)``. ``command`` is None for empty input.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return None, []
        command = COMMAND_ALIASES.get(tokens[0].lower())
        if command is None:
            raise InputError(f"unknown command '{tokens[0]}'. Type 'help'.")
        return command, tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of four string or int values
                (restaurant_x, restaurant_y, customer_x, customer_y).

        Returns:
            List of four integers.

        Raises:
            InputError: If the count, type, or range is invalid.
        """
        if len(tokens) != 4:
            raise InputError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise InputError(f"'{token}' is not an integer") from None
            if not self.MIN_COORD <= value <= self.MAX_COORD:
                raise InputError(f"coordinate {value} out of range "
                                 f"{self.MIN_COORD}-{self.MAX_COORD}")
            values.append(value)
        return values
