"""Command parsing and input validation for the dispatch simulator."""

MIN_COORD = 0
MAX_COORD = 800

COMMAND_ALIASES = {
    "start": "start",
    "s": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "ri": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "run": "run",
    "ru": "run",
    "save": "save",
    "sv": "save",
    "help": "help",
    "h": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
    "x": "quit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [s]  Create an order: restaurant then customer
                            coordinates (integers 0-800). Prompts if omitted.
                            Assigns the best rider and shows the route/ETA.
  status               [st] Funds, riders (position, state, orders) and map.
  orders               [o]  Details of all orders.
  riders               [ri] Status-change log of all riders.
  map                  [m]  Current map with riders and active orders.
  tick [n]             [t]  Advance simulated time by n ticks (default 1).
  run                  [ru] Advance time until all orders are completed.
  save [file]          [sv] Save state (config, riders, orders) as JSON.
  help                 [h]  Show this help.
  quit / exit          [q]  Leave the program.
  !!                        Repeat the previous command.
"""


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Parses commands and validates user-supplied values."""

    def __init__(self):
        """Create the manager with an empty command history."""
        self.last_line = None

    def parse_command(self, line):
        """Parse one input line into a canonical command and arguments.

        Args:
            line: Raw text entered by the user.

        Returns:
            Tuple (command_name_or_None, argument_list).

        Raises:
            InputError: If the command is unknown or '!!' has no history.
        """
        if line is None:
            return None, []
        text = line.strip()
        if not text:
            return None, []
        if text == "!!":
            if not self.last_line:
                raise InputError("no previous command to repeat")
            text = self.last_line
        self.last_line = text
        parts = text.replace(",", " ").split()
        command = COMMAND_ALIASES.get(parts[0].lower())
        if command is None:
            raise InputError(f"unknown command '{parts[0]}'; type 'help'")
        return command, parts[1:]

    @staticmethod
    def validate_coordinate(token):
        """Validate one coordinate token and return it as an int.

        Raises:
            InputError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except (TypeError, ValueError):
            raise InputError(f"'{token}' is not an integer") from None
        if not MIN_COORD <= value <= MAX_COORD:
            raise InputError(
                f"coordinate {value} out of range {MIN_COORD}-{MAX_COORD}")
        return value

    def parse_coordinates(self, tokens):
        """Validate exactly four coordinate tokens.

        Args:
            tokens: Iterable of strings:
                restaurant_x restaurant_y customer_x customer_y

        Returns:
            Tuple of four integers.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise InputError(
                f"expected 4 coordinates (restaurant x y, customer x y), "
                f"got {len(tokens)}")
        return tuple(self.validate_coordinate(t) for t in tokens)

    def prompt_coordinates(self, input_func):
        """Ask the user for four coordinates.

        Args:
            input_func: Callable used to read a line (e.g. input).

        Returns:
            Tuple of four integers.

        Raises:
            InputError: If input is cancelled or invalid.
        """
        try:
            line = input_func("coords> ")
        except EOFError:
            raise InputError("input cancelled") from None
        return self.parse_coordinates(line.replace(",", " ").split())

    def parse_positive_int(self, token, low, high):
        """Parse an integer argument within [low, high]."""
        try:
            value = int(token)
        except (TypeError, ValueError):
            raise InputError(f"'{token}' is not an integer") from None
        if not low <= value <= high:
            raise InputError(f"value {value} must be between {low} and {high}")
        return value
