"""Command parsing, validation and input history."""

from dataclasses import dataclass, field
from typing import List, Sequence

try:
    import readline  # noqa: F401  (line editing and history where available)
except ImportError:  # pragma: no cover - platform dependent
    readline = None

from path_planner import MAP_SIZE

COORD_MIN = 0
COORD_MAX = MAP_SIZE


class InputError(ValueError):
    """Raised when user input is invalid."""


@dataclass
class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name.
        arguments: Integer arguments.
        raw_args: Raw string arguments.
        text: Expanded command text (used for history).
    """

    name: str
    arguments: List[int] = field(default_factory=list)
    raw_args: List[str] = field(default_factory=list)
    text: str = ""


class InputManager:
    """Parses command lines, validates arguments and keeps history."""

    COMMAND_NAMES = ("start", "status", "orders", "riders", "map", "tick",
                     "save", "history", "help", "quit", "exit")
    ALIASES = {
        "n": "start",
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

    def __init__(self) -> None:
        """Create an input manager with an empty command history."""
        self.command_history: List[str] = []

    @staticmethod
    def read_line(prompt: str) -> str:
        """Read one line from standard input.

        End-of-file or Ctrl-C is converted to the "quit" command.
        """
        try:
            return input(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return "quit"

    def record(self, text: str) -> None:
        """Append an executed command to the history."""
        self.command_history.append(text)
        if len(self.command_history) > 1000:
            del self.command_history[:len(self.command_history) - 1000]

    @staticmethod
    def parse_integers(tokens: Sequence[str], allowed_counts: Sequence[int]) -> List[int]:
        """Convert tokens to integers and check the number of arguments.

        Raises:
            InputError: On non-integer tokens or a wrong argument count.
        """
        values: List[int] = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                raise InputError(f"'{token}' is not an integer.")
        if len(values) not in allowed_counts:
            expected = " or ".join(str(c) for c in allowed_counts)
            raise InputError(f"Expected {expected} integer arguments, got {len(values)}.")
        return values

    @staticmethod
    def validate_coordinates(values: Sequence[int]) -> List[int]:
        """Check that four coordinates are within the valid range.

        Raises:
            InputError: If the count is wrong or a value is out of range.
        """
        if len(values) != 4:
            raise InputError("Four coordinates are required: restaurant x y, customer x y.")
        for value in values:
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(f"Coordinate {value} is out of range "
                                 f"{COORD_MIN}-{COORD_MAX}.")
        return list(values)

    def parse(self, line: str) -> Command:
        """Parse a raw command line into a Command.

        The shortcut ``!!`` repeats the previous command.

        Raises:
            InputError: On empty, unknown or malformed commands.
        """
        text = line.strip()
        if not text:
            raise InputError("Empty command. Type 'help' for a list of commands.")
        if text == "!!":
            if not self.command_history:
                raise InputError("No previous command to repeat.")
            text = self.command_history[-1]
        tokens = text.split()
        token = tokens[0].lower()
        name = self.ALIASES.get(token, token)
        if name not in self.COMMAND_NAMES:
            raise InputError(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
        raw = tokens[1:]
        if name == "start":
            args = self.parse_integers(raw, (0, 4))
        elif name == "tick":
            args = self.parse_integers(raw, (0, 1))
            if args and args[0] < 1:
                raise InputError("tick count must be at least 1.")
        else:
            args = []
        return Command(name=name, arguments=args, raw_args=raw, text=text)
