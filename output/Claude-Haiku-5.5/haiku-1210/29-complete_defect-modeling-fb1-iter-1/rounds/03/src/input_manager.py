"""Command parsing, validation and input history."""

from grid import MAP_SIZE

COMMAND_ALIASES = {
    "start": "start",
    "s": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "step": "step",
    "t": "step",
    "history": "history",
    "h": "help",
    "help": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}

COORDINATE_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [s]  Create an order. Coordinates 0-800; prompts if omitted.
  status               [st] Show funds, riders and their orders.
  orders               [o]  Show all orders with timing and distance.
  riders               [r]  Show every rider status change event.
  map                  [m]  Show the ASCII map with riders and orders.
  step [n]             [t]  Advance the simulation by n ticks (default 1).
  history                   Show previously entered commands.
  !!                        Repeat the previous command.
  help                 [h]  Show this help.
  quit                 [q]  Save state and exit (also: exit).
An empty line advances the simulation by one tick."""


class CommandError(ValueError):
    """Raised for invalid user input."""


class InputManager:
    """Reads, validates and records user commands.

    Attributes:
        command_history: Entered command lines, oldest first.
    """

    def __init__(self, reader=None):
        self._reader = reader or input
        self.command_history = []
        self._enable_readline()

    def _enable_readline(self):
        """Enable line editing and arrow-key history where available."""
        try:
            import readline  # noqa: F401  pylint: disable=unused-import
        except ImportError:
            pass

    def read_line(self, prompt):
        """Read one raw line from the user, stripped of whitespace."""
        return self._reader(prompt).strip()

    def record(self, line):
        """Add a non-empty command line to the history."""
        if line:
            self.command_history.append(line)

    def expand_repeat(self, line):
        """Expand the ``!!`` shortcut into the previous command."""
        if line.strip() == "!!":
            if not self.command_history:
                raise CommandError("No previous command to repeat.")
            return self.command_history[-1]
        return line

    def parse_command(self, line):
        """Split a command line into a canonical command name and arguments.

        Returns:
            Tuple (command_name or None for empty input, list of arguments).

        Raises:
            CommandError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return None, []
        word = tokens[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            raise CommandError(f"Unknown command '{word}'. Type 'help' for the command list.")
        return command, tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: List of exactly four string tokens.

        Returns:
            List of four ints [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            CommandError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise CommandError("Expected 4 integer coordinates: "
                               "restaurant_x restaurant_y customer_x customer_y")
        values = []
        for name, token in zip(COORDINATE_NAMES, tokens):
            try:
                value = int(token)
            except ValueError:
                raise CommandError(f"{name} must be an integer, got '{token}'") from None
            if not 0 <= value <= MAP_SIZE:
                raise CommandError(f"{name} must be between 0 and {MAP_SIZE}, got {value}")
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Ask the user for four coordinates on a single line."""
        tokens = self.read_line("Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        return self.parse_coordinates(tokens)

    def parse_steps(self, tokens):
        """Parse the optional step count for the ``step`` command."""
        if not tokens:
            return 1
        try:
            steps = int(tokens[0])
        except ValueError:
            raise CommandError(f"step count must be an integer, got '{tokens[0]}'") from None
        if not 1 <= steps <= 1000:
            raise CommandError("step count must be between 1 and 1000")
        return steps
