"""Command parsing, shortcut resolution and input validation."""

import logging
from typing import Callable, List, Optional, Sequence, Tuple

from path_planner import MAP_SIZE

LOGGER = logging.getLogger(__name__)


class InputError(Exception):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Parses commands from the command line and validates arguments."""

    COMMANDS = {
        "start": "start", "s": "start",
        "status": "status", "st": "status",
        "orders": "orders", "o": "orders",
        "riders": "riders", "r": "riders",
        "map": "map", "m": "map",
        "tick": "tick", "t": "tick",
        "save": "save",
        "help": "help", "h": "help", "?": "help",
        "quit": "quit", "exit": "quit", "q": "quit",
    }

    def __init__(self, input_func: Callable[[str], str] = input,
                 output_func: Callable[..., None] = print) -> None:
        """Create the manager with injectable input/output functions."""
        self._input = input_func
        self._output = output_func

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line; treat end-of-file as the quit command."""
        try:
            return self._input(prompt)
        except EOFError:
            return "quit"

    def parse_line(self, line: str) -> Tuple[Optional[str], List[str]]:
        """Split a line into a canonical command and its arguments.

        Returns:
            (command, args). command is None for unknown commands or when the
            line is blank.
        """
        tokens = line.strip().split()
        if not tokens:
            return None, []
        command = self.COMMANDS.get(tokens[0].lower())
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Raises:
            InputError: If the count, type, or range is invalid.
        """
        if len(tokens) != 4:
            raise InputError(f"expected 4 integers (restaurant x y, customer x y), got {len(tokens)}")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask for the four coordinates of an order."""
        text = self.read_line(
            f"Enter restaurant_x restaurant_y customer_x customer_y (0-{MAP_SIZE}): ")
        return self.parse_coordinates(text.split())

    @staticmethod
    def setup_history() -> bool:
        """Enable line editing and command history when readline exists.

        Returns:
            True if readline history was enabled.
        """
        try:
            import readline  # noqa: F401  pylint: disable=unused-import
            readline.set_history_length(200)
            return True
        except (ImportError, AttributeError):
            return False

    def help_text(self) -> str:
        """Return the command help text."""
        return (
            "Commands:\n"
            "  start [rx ry cx cy]  (s)   Create an order and assign a rider\n"
            "  status               (st)  Funds, riders and their orders\n"
            "  orders               (o)   Details of all orders\n"
            "  riders               (r)   Status change log of all riders\n"
            "  map                  (m)   ASCII map with riders and orders\n"
            "  tick [n]             (t)   Advance the simulation n ticks (default 1)\n"
            "  save [file]                Save state to a JSON file\n"
            "  help                 (h)   Show this help\n"
            "  quit / exit          (q)   Exit the program\n"
            f"Coordinates are integers in 0-{MAP_SIZE}."
        )
