"""Command parsing, shortcut resolution, input validation and history."""

import logging

import config

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "start": "start", "n": "start",
    "status": "status", "s": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save", "v": "save",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (n)  Create an order: restaurant then customer, integers 0-800.
                             Runs the simulation until the order is delivered.
  status               (s)  System funds, tick, riders, their state and orders.
  orders               (o)  All orders with timing, distance and assigned rider.
  riders               (r)  Status change log for every rider.
  map                  (m)  ASCII map showing riders and active orders.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  save [file]          (v)  Save a JSON snapshot (default dispatch_snapshot.json).
  history              (hist) Show previously entered commands.
  help                 (h)  Show this help.
  quit                 (q)  Exit (also: exit)."""

PROMPT_LABELS = (
    "Restaurant X",
    "Restaurant Y",
    "Customer X",
    "Customer Y",
)


class InputError(ValueError):
    """Raised for invalid user input; the message is shown to the user."""


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        history: Non-empty command lines entered in this session.
    """

    def __init__(self, reader=input):
        """Create the manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader
        self.history = []
        self._setup_readline()

    @staticmethod
    def _setup_readline():
        """Enable arrow-key history editing when readline is available."""
        try:
            import readline  # pylint: disable=import-outside-toplevel,unused-import
            readline.set_history_length(200)
        except (ImportError, AttributeError):
            logger.debug("readline unavailable; line history editing disabled.")

    def read_line(self, prompt):
        """Read one stripped line and record it in history.

        Args:
            prompt: Prompt text.

        Returns:
            str: The stripped input line (may be empty).
        """
        line = self._reader(prompt).strip()
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def parse_command(line):
        """Split a command line into a canonical command and arguments.

        Args:
            line: Raw command text.

        Returns:
            tuple: (command or None, list of argument tokens).

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return None, []
        word = tokens[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            raise InputError(f"Unknown command '{word}'. Type 'help' for the list.")
        return command, tokens[1:]

    @staticmethod
    def validate_coordinate(text, label):
        """Validate one coordinate token.

        Args:
            text: Token text.
            label: Name used in error messages.

        Returns:
            int: The validated integer.

        Raises:
            InputError: If the token is not an integer or out of range.
        """
        try:
            value = int(str(text).strip())
        except ValueError as exc:
            raise InputError(f"{label} must be an integer, got '{text}'.") from exc
        if not 0 <= value <= config.MAP_SIZE:
            raise InputError(f"{label} must be between 0 and {config.MAP_SIZE}, "
                             f"got {value}.")
        return value

    def parse_coordinates(self, tokens):
        """Validate exactly four coordinate tokens.

        Args:
            tokens: Sequence of four tokens.

        Returns:
            list[int]: [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            InputError: If the count or any value is invalid.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise InputError("Expected 4 coordinates: restaurant_x restaurant_y "
                             f"customer_x customer_y (got {len(tokens)}).")
        return [self.validate_coordinate(tok, label)
                for tok, label in zip(tokens, PROMPT_LABELS)]

    def prompt_coordinates(self):
        """Interactively prompt for the four coordinates.

        Returns:
            list[int]: Validated coordinates.

        Raises:
            InputError: If any entered value is invalid.
        """
        values = []
        for label in PROMPT_LABELS:
            values.append(self.read_line(f"  {label} (0-{config.MAP_SIZE}): "))
        return self.parse_coordinates(values)

    @staticmethod
    def parse_count(tokens, default=1, maximum=100000):
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens.
            default: Value when no token is given.
            maximum: Upper bound.

        Returns:
            int: The parsed count.

        Raises:
            InputError: If the value is not a positive integer within bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError as exc:
            raise InputError(f"Expected a whole number, got '{tokens[0]}'.") from exc
        if value < 1 or value > maximum:
            raise InputError(f"Count must be between 1 and {maximum}.")
        return value
