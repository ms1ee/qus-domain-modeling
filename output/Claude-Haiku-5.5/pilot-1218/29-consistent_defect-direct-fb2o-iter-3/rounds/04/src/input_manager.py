"""Command parsing, input validation and command history."""

from typing import List, Optional, Sequence, Tuple


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


COORD_MIN = 0
COORD_MAX = 1000

COMMAND_ALIASES = {
    "s": "start",
    "t": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "w": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "quit",
    "exit": "quit",
    "hist": "history",
}


class InputManager:
    """Reads, parses and validates user commands."""

    def __init__(self, reader=input) -> None:
        """Create an input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader
        self.history: List[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one stripped line from the user."""
        return self._reader(prompt).strip()

    def record(self, line: str) -> None:
        """Append a command to the history."""
        self.history.append(line)

    def last_command(self) -> Optional[str]:
        """Return the most recent command, or None."""
        return self.history[-1] if self.history else None

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a line into a canonical command name and its arguments.

        Commas and whitespace both act as separators; command names are
        case-insensitive and shortcut keys are expanded.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        command = tokens[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> Tuple[int, int, int, int]:
        """Validate four tokens as integer coordinates in range 0-1000.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected 4 coordinates: restaurant_x restaurant_y "
                "customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer.") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(
                    f"Coordinate {value} is out of range "
                    f"{COORD_MIN}-{COORD_MAX}.")
            values.append(value)
        return values[0], values[1], values[2], values[3]

    def prompt_coordinates(self) -> Tuple[int, int, int, int]:
        """Ask the user for the four coordinates one by one."""
        labels = ["restaurant x", "restaurant y", "customer x", "customer y"]
        tokens = []
        for label in labels:
            tokens.append(self.read_line(f"  {label}: "))
        return self.parse_coordinates(tokens)
