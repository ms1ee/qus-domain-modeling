"""Command parsing, shortcut resolution, history and input validation."""

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    pass

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history", "h": "history",
    "save": "save", "v": "save",
    "help": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORDINATE_LABELS = [
    "restaurant x",
    "restaurant y",
    "customer x",
    "customer y",
]

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order; prompts for coordinates if omitted
  status               (st) Show system funds and every rider's state
  orders               (o)  Show all orders with timing and rider data
  riders               (r)  Show the status-change log of every rider
  map                  (m)  Show the street map with riders and active orders
  tick [n]             (t)  Advance the simulation by n ticks (default 1)
  history              (h)  Show previously entered commands
  save [file]          (v)  Save configuration, riders and orders as JSON
  help                 (?)  Show this help
  quit / exit          (q)  Leave the program
  !!                        Repeat the previous command
Coordinates are integers in the range 0-800."""


def resolve_command(name):
    """Return the canonical command name for a typed name or shortcut.

    Args:
        name: The text typed by the user (case-insensitive).

    Returns:
        Canonical command name, or None if the command is unknown.
    """
    return COMMAND_ALIASES.get(name.lower())


def parse_int(text, label):
    """Parse an integer typed by the user.

    Args:
        text: The raw text to parse.
        label: Human-readable name used in the error message.

    Returns:
        The parsed integer.

    Raises:
        ValueError: If the text is not an integer.
    """
    try:
        return int(str(text).strip())
    except ValueError:
        raise ValueError(f"{label} must be an integer, got '{text}'") from None


class InputManager:
    """Reads user commands, keeps history and validates coordinate input."""

    def __init__(self, input_func=input, output_func=print):
        """Create the manager.

        Args:
            input_func: Callable used to read a line (injectable for testing).
            output_func: Callable used to print messages.
        """
        self._input = input_func
        self._print = output_func
        self.history = []

    def read_line(self, prompt="dispatch> "):
        """Read one stripped line of input.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped input line.
        """
        return self._input(prompt).strip()

    def read_command(self):
        """Read and parse a command line.

        The shortcut ``!!`` repeats the previous command. Empty lines are
        ignored.

        Returns:
            Tuple ``(name, args)``. ``name`` is the canonical command name,
            ``None`` for an unknown command, or ``""`` for an empty line.
            ``args`` is the list of remaining tokens.
        """
        line = self.read_line()
        if line == "!!":
            if not self.history:
                return "", []
            line = self.history[-1]
        if not line:
            return "", []
        self.history.append(line)
        parts = line.split()
        return resolve_command(parts[0]), parts[1:]

    def read_coordinates(self, args):
        """Obtain and validate the four order coordinates.

        Args:
            args: Tokens typed after ``start``. Either empty (prompt for each
                coordinate) or exactly four integers.

        Returns:
            List of four integers ``[rx, ry, cx, cy]``.

        Raises:
            ValueError: If the count or type of the values is wrong.
        """
        if not args:
            values = [self.read_line(f"  {label} (0-800): ") for label in COORDINATE_LABELS]
        elif len(args) == 4:
            values = args
        else:
            raise ValueError("start expects exactly 4 integers: "
                             "restaurant_x restaurant_y customer_x customer_y")
        return [parse_int(value, label) for value, label in zip(values, COORDINATE_LABELS)]

    def show_history(self):
        """Print the command history with line numbers."""
        if not self.history:
            self._print("No commands in history.")
            return
        for index, line in enumerate(self.history, start=1):
            self._print(f"{index:>4}  {line}")

    @staticmethod
    def help_text():
        """Return the help text listing every command and shortcut."""
        return HELP_TEXT
