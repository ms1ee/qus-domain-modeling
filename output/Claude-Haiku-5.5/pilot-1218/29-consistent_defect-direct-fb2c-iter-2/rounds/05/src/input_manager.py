"""Command parsing, shortcut resolution, input validation and command history."""

import logging

from config import CONFIG

try:
    import readline  # noqa: F401  (enables arrow-key history where available)
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x/y, customer x/y, 0-1000).
                       Prompts for the four values if none are given.
                       Shortcut: a
  status               Show system funds, time, and every rider's status.
                       Shortcut: s
  orders               Show all orders with time, locations, distance, rider.
                       Shortcut: o
  riders               Show every recorded status change for all riders.
                       Shortcut: r
  map                  Show the 16x16 ASCII map of riders and active orders.
                       Shortcut: m
  tick [n]             Advance the simulation by n ticks (default 1).
                       Shortcut: t
  save [path]          Save system state as JSON (default dispatch_state.json).
                       Shortcut: w
  help                 Show this help. Shortcut: h or ?
  quit / exit          Leave the program. Shortcut: q"""

COMMAND_ALIASES = {
    "start": "start", "a": "start",
    "status": "status", "s": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save", "w": "save",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputError(ValueError):
    """Raised when user input cannot be parsed or validated."""


class InputManager:
    """Reads lines from the user, parses commands and validates arguments."""

    def __init__(self):
        """Create an input manager with an empty command history."""
        self._history = []

    def read_line(self, prompt):
        """Read one line from standard input and record it in the history.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped input line (may be empty).

        Raises:
            EOFError: If the input stream is closed.
            KeyboardInterrupt: If the user interrupts input.
        """
        line = input(prompt).strip()
        if line:
            self._history.append(line)
        return line

    def history(self):
        """Return a copy of the entered command history."""
        return list(self._history)

    def parse(self, line):
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple (command, args). ``command`` is None for an empty line.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return None, []
        name = tokens[0].lower()
        command = COMMAND_ALIASES.get(name)
        if command is None:
            raise InputError(f"unknown command '{tokens[0]}'. Type 'help' for the command list.")
        return command, tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four coordinate tokens and convert them to integers.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List of four integers.

        Raises:
            InputError: If the count is wrong, a token is not an integer,
                or a value is outside the allowed range.
        """
        if len(tokens) != 4:
            raise InputError("expected four integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        labels = ("restaurant x", "restaurant y", "customer x", "customer y")
        low, high = CONFIG["input_min"], CONFIG["input_max"]
        for label, token in zip(labels, tokens):
            try:
                value = int(token)
            except (TypeError, ValueError) as exc:
                raise InputError(f"{label} must be an integer, got '{token}'") from exc
            if not low <= value <= high:
                raise InputError(f"{label} = {value} is outside the allowed range {low}-{high}")
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Prompt the user for four coordinates on a single line.

        Returns:
            List of four validated integers.

        Raises:
            InputError: If the input is invalid.
        """
        line = self.read_line("Enter restaurant_x restaurant_y customer_x customer_y: ")
        return self.parse_coordinates(line.split())

    def parse_positive_int(self, token, name, maximum):
        """Parse a positive integer argument with an upper bound.

        Args:
            token: String token to parse.
            name: Argument name used in error messages.
            maximum: Largest permitted value.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except (TypeError, ValueError) as exc:
            raise InputError(f"{name} must be an integer, got '{token}'") from exc
        if not 1 <= value <= maximum:
            raise InputError(f"{name} must be between 1 and {maximum}")
        return value
