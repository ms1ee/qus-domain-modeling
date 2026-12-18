"""Command-line input handling: parsing, validation, history and shortcuts."""

import logging
from typing import Callable, List, Tuple

try:
    import readline  # noqa: F401  (enables line editing and history where available)
except ImportError:  # pragma: no cover - platform dependent
    readline = None

from order_model import MAP_SIZE

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "history",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

COMMAND_HELP = {
    "start": "start [rx ry cx cy]  - create an order (restaurant + customer coords 0-800)",
    "status": "status              - system funds, riders and their orders",
    "orders": "orders              - details of all orders",
    "riders": "riders              - every rider status change log",
    "map": "map                 - ASCII map of riders and active orders",
    "tick": "tick [n]             - advance the simulation by n ticks (default 1)",
    "history": "history             - show command history",
    "save": "save [path]         - save configuration, riders and orders to JSON",
    "help": "help                - show this help",
    "quit": "quit / exit         - leave the program",
}


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        history: Every non-empty command line entered, in order.
    """

    def __init__(
        self,
        reader: Callable[[str], str] = input,
        writer: Callable[..., None] = print,
    ) -> None:
        """Create the input manager.

        Args:
            reader: Function used to read a line (default ``input``).
            writer: Function used to print messages (default ``print``).
        """
        self._reader = reader
        self._writer = writer
        self.history: List[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line, strip it and record it in the history.

        Args:
            prompt: Prompt displayed to the user.

        Returns:
            The stripped input line (may be empty).
        """
        line = self._reader(prompt).strip()
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def resolve_command(word: str) -> str:
        """Map a shortcut key to its full command name."""
        lowered = word.lower()
        return COMMAND_ALIASES.get(lowered, lowered)

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a command name and arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple of ``(command, arguments)``. ``command`` is empty for blank input.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        return self.resolve_command(tokens[0]), tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Commas are accepted as separators as well as spaces.

        Args:
            tokens: Textual tokens, e.g. ``["100", "200", "300", "400"]``.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: If the count is wrong, a token is not an integer, or a
                value is out of range.
        """
        parts = " ".join(tokens).replace(",", " ").split()
        if len(parts) != 4:
            raise InputError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x "
                f"customer_y), got {len(parts)}"
            )
        values: List[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise InputError(f"'{part}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask the user for four coordinates.

        Returns:
            Validated coordinate list.

        Raises:
            InputError: If the input is invalid.
        """
        line = self.read_line("Enter restaurant_x restaurant_y customer_x customer_y: ")
        return self.parse_coordinates(line.split())

    @staticmethod
    def help_text() -> str:
        """Return the help text listing all commands."""
        lines = ["Available commands (shortcut in brackets where available):"]
        shortcuts = {}
        for key, command in COMMAND_ALIASES.items():
            shortcuts.setdefault(command, []).append(key)
        for command, description in COMMAND_HELP.items():
            keys = ", ".join(shortcuts.get(command, []))
            tag = f" [{keys}]" if keys else ""
            lines.append(f"  {description}{tag}")
        return "\n".join(lines)
