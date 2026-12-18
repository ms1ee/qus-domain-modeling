"""Command parsing, shortcut handling, history and input validation."""

from typing import Callable, List, Sequence, Tuple

try:  # enables line editing and arrow-key history where available
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    pass

MAP_MIN = 0
MAP_MAX = 800
COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")
COMMANDS = ("start", "status", "orders", "riders", "map", "tick", "save",
            "load", "history", "help", "quit", "exit")
ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "ld": "load",
    "h": "history",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputError(ValueError):
    """Raised when user input is invalid."""


class InputManager:
    """Reads, expands and validates user commands."""

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create the manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader
        self.history: List[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read one raw line. End-of-file is reported as ``quit``."""
        try:
            line = self._reader(prompt)
        except EOFError:
            return "quit"
        return line.strip()

    def read_command(self, prompt: str = "> ") -> str:
        """Read a command, expanding ``!!`` and ``!n`` history shortcuts.

        Returns:
            The command text that should be executed (may be empty).

        Raises:
            InputError: If a history shortcut refers to a missing entry.
        """
        line = self.read_line(prompt)
        if line == "!!":
            if not self.history:
                raise InputError("no command history yet")
            line = self.history[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"no history entry {index}")
            line = self.history[index - 1]
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def parse(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a normalized command and arguments.

        Raises:
            InputError: If the command is unknown.
        """
        parts = line.split()
        if not parts:
            return "", []
        name = parts[0].lower()
        command = ALIASES.get(name, name)
        if command not in COMMANDS:
            raise InputError(f"unknown command '{parts[0]}'. Type 'help'.")
        return command, parts[1:]

    @staticmethod
    def parse_coordinate(token: str, label: str = "coordinate") -> int:
        """Parse one coordinate token as an integer within 0-800.

        Raises:
            InputError: If the token is not an integer or out of range.
        """
        try:
            value = int(token)
        except ValueError as exc:
            raise InputError(f"{label} '{token}' is not an integer") from exc
        if not MAP_MIN <= value <= MAP_MAX:
            raise InputError(
                f"{label} {value} is out of range {MAP_MIN}-{MAP_MAX}")
        return value

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse exactly four coordinates: restaurant x/y and customer x/y.

        Raises:
            InputError: If the count or any value is invalid.
        """
        if len(tokens) != 4:
            raise InputError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y (0-800 each)")
        return [InputManager.parse_coordinate(t, label)
                for t, label in zip(tokens, COORDINATE_LABELS)]

    @staticmethod
    def parse_count(tokens: Sequence[str], default: int = 1,
                    maximum: int = 10000) -> int:
        """Parse an optional positive repeat count.

        Raises:
            InputError: If the value is not a positive integer within limits.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError as exc:
            raise InputError(f"'{tokens[0]}' is not an integer") from exc
        if not 1 <= value <= maximum:
            raise InputError(f"count must be between 1 and {maximum}")
        return value
