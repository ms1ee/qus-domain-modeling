"""Command parsing, shortcut keys, history and input validation."""

import config

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s) Submit an order: restaurant then customer x y (0-800).
                            Prompts for coordinates if none are given.
  status               (t) Show system funds, riders and their orders.
  orders               (o) Show all orders with time, distance and rider.
  riders               (r) Show every rider's status-change log.
  map                  (m) Show the ASCII map with riders and active orders.
  tick [n]             (n) Advance simulated time by n ticks (default 1).
  save [path]              Save a JSON snapshot of the system state.
  history              (y) Show previously entered commands.
  help                 (h) Show this help text.
  quit | exit          (q/e) Exit the program.
"""

COMMAND_ALIASES = {
    "s": "start",
    "t": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "n": "tick",
    "y": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
}


class InputManager:
    """Reads and validates user commands."""

    def __init__(self, reader=None):
        """Create the input manager.

        Args:
            reader: Optional callable used to read a line (defaults to input).
        """
        self._reader = reader or input
        self._history = []
        self._setup_readline()

    @staticmethod
    def _setup_readline():
        """Enable arrow-key history editing where readline is available."""
        try:
            import readline  # noqa: F401  (side effect: line editing)
            readline.set_history_length(200)
        except ImportError:
            pass

    def read_line(self, prompt):
        """Read one raw line. May raise EOFError or KeyboardInterrupt."""
        return self._reader(prompt)

    def read_command(self, prompt="dispatch> "):
        """Read one command line and record it in the history.

        Returns:
            The stripped command line (may be empty).
        """
        line = self.read_line(prompt).strip()
        if line:
            self._history.append(line)
        return line

    def history(self):
        """Return the list of previously entered command lines."""
        return list(self._history)

    @staticmethod
    def parse_command(line):
        """Split a command line into a normalised command and its arguments.

        Args:
            line: Raw command text.

        Returns:
            Tuple (command, args) where command is lower-case and aliases are
            expanded. The command is "" for blank input.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        command = tokens[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates given as tokens.

        Commas are accepted as separators.

        Args:
            tokens: Iterable of strings.

        Returns:
            List of four ints [rx, ry, cx, cy].

        Raises:
            ValueError: With a descriptive message on any problem.
        """
        text = " ".join(tokens).replace(",", " ")
        parts = text.split()
        if len(parts) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant x y, customer x y), "
                f"got {len(parts)}")
        values = []
        for part in parts:
            try:
                values.append(int(part))
            except ValueError:
                raise ValueError(f"'{part}' is not an integer")
        for value in values:
            if not 0 <= value <= config.MAP_SIZE:
                raise ValueError(
                    f"coordinate {value} is out of range 0-{config.MAP_SIZE}")
        return values

    def prompt_coordinates(self):
        """Interactively ask for four valid coordinates.

        Returns:
            List of four ints, or None if the user cancels with a blank line.
        """
        prompt = ("Enter restaurant x y and customer x y (0-800), "
                  "blank to cancel: ")
        while True:
            line = self.read_line(prompt).strip()
            if not line:
                return None
            try:
                return self.parse_coordinates(line.split())
            except ValueError as exc:
                print(f"Invalid input: {exc}. Please try again.")
