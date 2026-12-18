"""Command parsing, shortcut handling, history and input validation."""

import logging
from typing import List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 1000

COMMAND_ALIASES = {
    "start": "start",
    "s": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "save": "save",
    "history": "history",
    "h": "history",
    "help": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Place an order: restaurant then customer x y (0-1000)
  status               (st) Show funds, riders and their orders
  orders               (o)  Show all orders with timing and rider
  riders               (r)  Show every rider status-change record
  map                  (m)  Show the ASCII map
  tick [n]             (t)  Advance the simulation by n ticks (default 1)
  save [path]               Save the system state to a JSON file
  history              (h)  Show command history
  !! / !n                   Repeat the last command / the n-th command
  help                 (?)  Show this help
  quit                 (q)  Exit (exit also works)"""


class InputError(ValueError):
    """Raised for invalid user input; the message is shown to the user."""


class InputManager:
    """Parses and validates user commands.

    Attributes:
        command_history: Successfully entered command lines, oldest first.
    """

    def __init__(self) -> None:
        self.command_history: List[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read one line from standard input.

        Returns ``"quit"`` on end-of-file so the program terminates cleanly.
        """
        try:
            return input(prompt)
        except EOFError:
            return "quit"

    def record(self, line: str) -> None:
        """Append a command line to the history."""
        self.command_history.append(line.strip())

    def expand_history(self, line: str) -> str:
        """Resolve the ``!!`` and ``!n`` history shortcuts.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        text = line.strip()
        if text == "!!":
            if not self.command_history:
                raise InputError("No previous command in history.")
            return self.command_history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.command_history):
                raise InputError(f"History entry {index} does not exist.")
            return self.command_history[index - 1]
        return text

    def parse_command(self, line: str) -> Tuple[Optional[str], List[str]]:
        """Split a command line into a canonical command name and arguments.

        Returns:
            ``(command, args)``; command is None for an empty line.

        Raises:
            InputError: For unknown commands.
        """
        tokens = line.strip().split()
        if not tokens:
            return None, []
        word = tokens[0].lower()
        if word not in COMMAND_ALIASES:
            raise InputError(f"Unknown command '{tokens[0]}'. "
                             f"Type 'help' for the command list.")
        return COMMAND_ALIASES[word], tokens[1:]

    def validate_coordinate(self, value: int) -> int:
        """Ensure a coordinate lies in the accepted input range 0-1000."""
        if not COORD_MIN <= value <= COORD_MAX:
            raise InputError(f"Coordinate {value} is out of range "
                             f"({COORD_MIN}-{COORD_MAX}).")
        return value

    def parse_coordinates(self, tokens: Sequence[str]) -> Tuple[int, int, int, int]:
        """Parse and validate four integer coordinates.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The four validated integers as a tuple.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError("Expected 4 integer coordinates: restaurant_x "
                             f"restaurant_y customer_x customer_y "
                             f"(got {len(tokens)}).")
        values = []
        for token in tokens:
            try:
                number = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer.") from None
            values.append(self.validate_coordinate(number))
        return values[0], values[1], values[2], values[3]

    def parse_tick_count(self, args: Sequence[str]) -> int:
        """Parse the optional tick count argument (1-10000, default 1)."""
        if not args:
            return 1
        try:
            count = int(args[0])
        except ValueError:
            raise InputError(f"'{args[0]}' is not an integer.") from None
        if not 1 <= count <= 10000:
            raise InputError("Tick count must be between 1 and 10000.")
        return count
