"""Command parsing, shortcut resolution and input validation."""

from typing import List, Tuple

from grid_map import MAP_SIZE

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "e": "exit",
}

COORDINATE_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
COORD_MIN = 0
COORD_MAX = MAP_SIZE


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads commands, keeps history and validates coordinates.

    Attributes:
        command_history: Every accepted command line in order.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.command_history: List[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read one line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped input line.

        Raises:
            EOFError: At end of input.
        """
        return input(prompt).strip()

    def resolve(self, line: str) -> Tuple[str, List[str]]:
        """Split a raw line into a command name and arguments.

        Supports shortcut keys (e.g. ``s`` for ``start``) and ``!!`` to
        repeat the previous command.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command, arguments)``; command is empty for blank input.

        Raises:
            InputError: If ``!!`` is used with an empty history.
        """
        stripped = line.strip()
        if not stripped:
            return "", []
        tokens = stripped.split()
        if tokens[0] == "!!":
            if not self.command_history:
                raise InputError("No previous command to repeat.")
            stripped = self.command_history[-1]
            tokens = stripped.split()
        self.command_history.append(stripped)
        head = tokens[0].lower()
        command = COMMAND_ALIASES.get(head, head)
        return command, tokens[1:]

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Textual tokens ``[rx, ry, cx, cy]``.

        Returns:
            List of four integers.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(
                f"Expected 4 integer coordinates, got {len(tokens)}. "
                "Format: restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for name, token in zip(COORDINATE_NAMES, tokens):
            try:
                value = int(token)
            except ValueError:
                raise InputError(
                    f"{name} must be an integer, got '{token}'.") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(
                    f"{name}={value} is out of range "
                    f"({COORD_MIN}-{COORD_MAX}).")
            values.append(value)
        return values
