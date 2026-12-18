"""Command parsing, shortcut expansion, command history and input validation."""

from collections import deque

COORD_MIN = 0
COORD_MAX = 1000
COORD_LABELS = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")

COMMANDS = {"start", "status", "orders", "riders", "map", "tick",
            "help", "history", "quit", "exit"}

ALIASES = {
    "a": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-1000 each)
  status (s)           Show system funds and every rider's status
  orders (o)           Show details for all orders
  riders (r)           Show the status-change log of every rider
  map (m)              Show the ASCII map with riders and active orders
  tick [n] (t)         Advance simulated time by n ticks (default 1)
  history              Show recent commands
  !! / !n              Repeat the last command / the n-th command in history
  help (h, ?)          Show this help
  quit (q) / exit (x)  Leave the program"""


class InputError(ValueError):
    """Raised when user input is invalid."""


class InputManager:
    """Reads, expands, parses and validates user commands."""

    def __init__(self, history_size=100):
        """Create the input manager.

        Args:
            history_size: Maximum number of remembered commands.
        """
        self._history = deque(maxlen=history_size)

    @property
    def history(self):
        """Remembered commands, oldest first."""
        return list(self._history)

    def read_line(self, prompt="> "):
        """Read one line from standard input and strip whitespace."""
        return input(prompt).strip()

    def expand(self, line):
        """Expand history shortcuts ``!!`` and ``!n``.

        Args:
            line: Raw input line.

        Returns:
            The expanded command line.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        tokens = line.split()
        if not tokens:
            return ""
        head = tokens[0]
        if head == "!!":
            if not self._history:
                raise InputError("No previous command to repeat.")
            return self._history[-1]
        if head.startswith("!") and head[1:].isdigit():
            index = int(head[1:])
            if not 1 <= index <= len(self._history):
                raise InputError("History entry %d does not exist." % index)
            return self._history[index - 1]
        return line

    def remember(self, line):
        """Store a command in the history (empty lines are ignored)."""
        if line.strip():
            self._history.append(line.strip())

    def parse_command(self, line):
        """Split a command line into a canonical name and its arguments.

        Args:
            line: Command line (already expanded).

        Returns:
            Tuple ``(name, args)``.

        Raises:
            InputError: If the command is empty or unknown.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("Empty command. Type 'help' for the command list.")
        head = tokens[0].lower()
        name = ALIASES.get(head, head)
        if name not in COMMANDS:
            raise InputError("Unknown command '%s'. Type 'help' for the command "
                             "list." % tokens[0])
        return name, tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List of four ints ``[rx, ry, cx, cy]``.

        Raises:
            InputError: On a wrong count, a non-integer or out-of-range value.
        """
        if len(tokens) != 4:
            raise InputError("Expected 4 integer coordinates: restaurant_x "
                             "restaurant_y customer_x customer_y (got %d)."
                             % len(tokens))
        values = []
        for label, token in zip(COORD_LABELS, tokens):
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise InputError("%s must be an integer, got '%s'."
                                 % (label, token))
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError("%s=%d is out of range (%d-%d)."
                                 % (label, value, COORD_MIN, COORD_MAX))
            values.append(value)
        return values
