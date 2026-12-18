"""Command parsing, validation and command history.

Supported commands (shortcut in parentheses):
    start (s), status (st), orders (o), riders (r), map (m), tick (tk),
    save (sv), history (hist), help (h), quit (q / exit).
Shortcut ``!!`` repeats the last command and ``!n`` repeats history item n.
"""

from typing import List, Optional, Sequence, Tuple

from config import CONFIG

COMMAND_ALIASES = {
    "s": "start",
    "start": "start",
    "st": "status",
    "status": "status",
    "o": "orders",
    "orders": "orders",
    "r": "riders",
    "riders": "riders",
    "m": "map",
    "map": "map",
    "tk": "tick",
    "tick": "tick",
    "sv": "save",
    "save": "save",
    "hist": "history",
    "history": "history",
    "h": "help",
    "?": "help",
    "help": "help",
    "q": "quit",
    "quit": "quit",
    "exit": "quit",
}

COORDINATE_LABELS = ["Restaurant X", "Restaurant Y", "Customer X", "Customer Y"]


class InputManager:
    """Reads, expands and validates user commands.

    Attributes:
        command_history: Executed command lines, oldest first.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.command_history: List[str] = []

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read one raw line from standard input.

        Args:
            prompt: Prompt string.

        Returns:
            The stripped input line (may be empty).
        """
        return input(prompt).strip()

    def expand_history(self, line: str) -> str:
        """Resolve ``!!`` and ``!n`` shortcuts.

        Args:
            line: Raw command line.

        Returns:
            The command to execute.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        if line == "!!":
            if not self.command_history:
                raise ValueError("no previous command to repeat")
            return self.command_history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                raise ValueError(f"no history entry {index}")
            return self.command_history[index - 1]
        return line

    def record(self, line: str) -> None:
        """Append an executed command to the history."""
        self.command_history.append(line)

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Command line.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise ValueError("empty command")
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            raise ValueError(f"unknown command '{tokens[0]}' (type 'help')")
        return name, tokens[1:]

    def parse_coordinate(self, token: str, label: str) -> int:
        """Validate one coordinate token.

        Args:
            token: Raw text entered by the user.
            label: Name used in error messages.

        Returns:
            The integer value.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        try:
            value = int(str(token).strip())
        except ValueError:
            raise ValueError(
                f"{label} must be an integer, got '{token}'") from None
        lo, hi = CONFIG["coord_min"], CONFIG["coord_max"]
        if not lo <= value <= hi:
            raise ValueError(f"{label} must be between {lo} and {hi}, got {value}")
        return value

    def parse_coordinates(self, args: Sequence[str]) -> List[int]:
        """Validate the four coordinates of a ``start`` command.

        Args:
            args: Four raw tokens.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count or any value is invalid.
        """
        if len(args) != 4:
            raise ValueError(
                "start needs 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        return [self.parse_coordinate(token, label)
                for token, label in zip(args, COORDINATE_LABELS)]

    def prompt_coordinates(self, reader=input) -> List[int]:
        """Interactively ask for the four coordinates.

        Args:
            reader: Callable used to read a line (defaults to input).

        Returns:
            Validated coordinate list.
        """
        values = []
        for label in COORDINATE_LABELS:
            raw = reader(f"{label} (0-{CONFIG['coord_max']}): ")
            values.append(self.parse_coordinate(raw, label))
        return values

    def parse_positive_int(self, args: Sequence[str], default: int,
                           upper: int) -> int:
        """Parse an optional positive integer argument.

        Args:
            args: Command arguments.
            default: Value used when no argument is given.
            upper: Maximum allowed value.

        Returns:
            The parsed integer.

        Raises:
            ValueError: If the argument is not an integer in range.
        """
        if not args:
            return default
        try:
            value = int(args[0])
        except ValueError:
            raise ValueError(f"expected an integer, got '{args[0]}'") from None
        if not 1 <= value <= upper:
            raise ValueError(f"value must be between 1 and {upper}")
        return value

    def help_text(self) -> str:
        """Return the command reference text."""
        return "\n".join([
            "Commands:",
            "  start <rx> <ry> <cx> <cy>  (s)   place an order and run delivery",
            "  status                     (st)  funds, time, riders and orders",
            "  orders                     (o)   all order details",
            "  riders                     (r)   rider status-change log",
            "  map                        (m)   ASCII map of riders and orders",
            "  tick [n]                   (tk)  advance the simulation n ticks",
            "  save [file]                (sv)  save state as JSON",
            "  history                    (hist) list executed commands",
            "  help                       (h)   show this help",
            "  quit / exit                (q)   leave the program",
            "Shortcuts: !! repeats the last command, !n repeats history item n.",
        ])
