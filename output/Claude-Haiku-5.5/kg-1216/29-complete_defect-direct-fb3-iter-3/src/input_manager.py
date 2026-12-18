"""Command-line input: reading lines, history, shortcuts and validation."""

from order_model import validate_coordinate

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)   Place an order: restaurant x y, customer x y
                             (0-800). Prompts if no values are given.
  status               (st)  Funds, clock, pending orders and every rider.
  orders               (o)   Details of all orders.
  riders               (r)   Log of every rider status change.
  map                  (m)   ASCII map of riders and open orders.
  tick [n]             (t)   Advance the simulation by n ticks (default 1).
  save [path]                Save a JSON snapshot of the system state.
  history              (h)   Show command history.
  !! / !n                    Repeat the last command / command number n.
  help                 (?)   Show this help.
  quit                 (q)   Exit (also: exit).
"""

COMMAND_ALIASES = {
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


class InputManager:
    """Reads and parses user commands and validates their arguments."""

    def __init__(self, reader=None):
        """Create an input manager.

        Args:
            reader: Callable used to read a line (defaults to input()).
        """
        self._reader = reader or input
        self.history = []
        self._readline = None
        try:
            import readline  # noqa: F401  (enables line editing if present)
            self._readline = readline
        except ImportError:
            self._readline = None

    def read_line(self, prompt="dispatch> "):
        """Read one line, expand history shortcuts and record it.

        Returns:
            The stripped (and possibly expanded) command line.

        Raises:
            ValueError: If a history shortcut cannot be resolved.
        """
        raw = self._reader(prompt).strip()
        line = self._expand_history(raw)
        if line:
            self.history.append(line)
            if self._readline is not None:
                self._readline.add_history(line)
        return line

    def _expand_history(self, line):
        """Expand '!!' and '!n' history shortcuts."""
        if not line.startswith("!"):
            return line
        if not self.history:
            raise ValueError("command history is empty")
        if line == "!!":
            return self.history[-1]
        if line[1:].isdigit():
            index = int(line[1:])
            if 1 <= index <= len(self.history):
                return self.history[index - 1]
            raise ValueError(f"no history entry {index}")
        raise ValueError(f"unknown history shortcut '{line}'")

    @staticmethod
    def parse_command(line):
        """Split a command line into (command, arguments).

        Returns:
            Tuple (canonical_command, [args]).

        Raises:
            ValueError: If the command is unknown.
        """
        parts = line.split()
        if not parts:
            return None, []
        word = parts[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            raise ValueError(f"unknown command '{parts[0]}'. "
                             "Type 'help' for a list of commands.")
        return command, parts[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Parse four integer coordinates from tokens.

        Commas or spaces may separate the values.

        Args:
            tokens: Sequence of strings.

        Returns:
            List of four validated integers
            [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        parts = " ".join(tokens).replace(",", " ").split()
        if len(parts) != 4:
            raise ValueError("expected 4 integer coordinates: restaurant x y "
                             f"and customer x y (got {len(parts)})")
        values = []
        for part in parts:
            try:
                number = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
            values.append(validate_coordinate(number))
        return values

    def prompt_coordinates(self):
        """Prompt for four coordinates and return them validated."""
        line = self.read_line("Enter restaurant x y and customer x y "
                              "(0-800): ")
        return self.parse_coordinates([line])

    def format_history(self):
        """Return the numbered command history as text."""
        if not self.history:
            return "History is empty."
        return "\n".join(f"{i:>4}  {cmd}"
                         for i, cmd in enumerate(self.history, start=1))
