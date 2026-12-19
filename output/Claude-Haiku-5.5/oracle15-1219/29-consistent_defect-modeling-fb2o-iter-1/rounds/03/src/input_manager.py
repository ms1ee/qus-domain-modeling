"""Command parsing, shortcut resolution and input validation."""

from typing import Callable, List, Optional, Sequence, Tuple

COORD_MIN = 0
COORD_MAX = 1000
COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save", "w": "save",
    "history": "history", "h": "history",
    "help": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer coordinates (0-1000).
                             Assigns a rider, shows the route map, and runs until delivered.
  status               (st) Show system funds and every rider's state and orders.
  orders               (o)  Show all orders with distance, time taken and rider.
  riders               (r)  Show every recorded rider status change.
  map                  (m)  Show the ASCII map with riders and active orders.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  save [path]          (w)  Save the state as JSON (default: state.json).
  history              (h)  Show previously entered commands.
  !!                        Repeat the last command.
  help                 (?)  Show this help.
  quit / exit          (q)  Exit the program."""


class CommandError(ValueError):
    """Raised for invalid user input or unknown commands."""


class InputManager:
    """Parses user commands and validates their arguments.

    Attributes:
        command_history: Commands entered by the user, in order.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.command_history: List[str] = []

    def resolve_line(self, line: str) -> str:
        """Expand the ``!!`` shortcut to the previous command.

        Args:
            line: Raw input line.

        Returns:
            The line to execute.

        Raises:
            CommandError: If ``!!`` is used with no previous command.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.command_history:
                raise CommandError("No previous command to repeat.")
            return self.command_history[-1]
        return stripped

    def record(self, line: str) -> None:
        """Append a command to the history."""
        self.command_history.append(line)

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a line into a canonical command name and its arguments.

        Args:
            line: Command line.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            CommandError: If the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        if name not in COMMAND_ALIASES:
            raise CommandError(f"Unknown command '{tokens[0]}'. Type 'help' for the list.")
        return COMMAND_ALIASES[name], tokens[1:]

    def parse_int(self, text: str, field: str) -> int:
        """Parse an integer argument with a helpful error message.

        Args:
            text: Text to parse.
            field: Field name used in error messages.

        Raises:
            CommandError: If the text is not an integer.
        """
        try:
            return int(text)
        except ValueError:
            raise CommandError(f"{field} must be an integer, got '{text}'.") from None

    def validate_coordinates(self, values: Sequence[int]) -> List[int]:
        """Check that each coordinate lies in the range 0-1000.

        Args:
            values: Four integer coordinates.

        Returns:
            The validated list.

        Raises:
            CommandError: If any value is out of range.
        """
        for label, value in zip(COORD_LABELS, values):
            if not COORD_MIN <= value <= COORD_MAX:
                raise CommandError(
                    f"{label} = {value} is out of range ({COORD_MIN}-{COORD_MAX})."
                )
        return list(values)

    def read_coordinates(self, args: Sequence[str],
                         reader: Callable[[str], str] = input) -> List[int]:
        """Obtain the four order coordinates from arguments or interactive prompts.

        Args:
            args: Command arguments; either empty (prompt) or exactly four values.
            reader: Function used to prompt for values (defaults to ``input``).

        Returns:
            Validated list ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            CommandError: On wrong argument count, non-integer or out-of-range values.
        """
        if len(args) not in (0, 4):
            raise CommandError("start expects exactly 4 integers: rx ry cx cy.")
        if args:
            raw = list(args)
        else:
            raw = [reader(f"  {label}: ") for label in COORD_LABELS]
        values = [self.parse_int(text, label)
                  for text, label in zip(raw, COORD_LABELS)]
        return self.validate_coordinates(values)

    def parse_tick_count(self, args: Sequence[str]) -> int:
        """Parse the optional tick count for the ``tick`` command.

        Args:
            args: Command arguments (zero or one integer).

        Returns:
            Number of ticks (1 to 10000).

        Raises:
            CommandError: On invalid input.
        """
        if not args:
            return 1
        count = self.parse_int(args[0], "tick count")
        if not 1 <= count <= 10000:
            raise CommandError("tick count must be between 1 and 10000.")
        return count

    def history_lines(self) -> List[str]:
        """Return the numbered command history."""
        return [f"{i:>4}  {cmd}" for i, cmd in enumerate(self.command_history, 1)]

    @staticmethod
    def help_text() -> str:
        """Return the help text listing all commands."""
        return HELP_TEXT
