"""Command parsing, coordinate validation and command history."""

import logging
from typing import List, Optional, Tuple

from order_model import validate_coordinate_pair  # noqa: F401 (re-export)
from path_planner import MAP_SIZE

try:  # Optional: enables arrow-key history on supported platforms.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover
    pass

logger = logging.getLogger(__name__)

KNOWN_COMMANDS = {"start", "status", "orders", "riders", "map", "tick",
                  "save", "help", "quit", "exit"}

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
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800) and assign a rider
  status (st)          Show funds, riders and consistency check
  orders (o)           Show all orders
  riders (r)           Show rider event logs
  map (m)              Show the ASCII city map with riders and orders
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  save [path] (sv)     Save system state to a JSON file
  help (h, ?)          Show this help
  quit / exit (q, x)   Leave the program
Shortcuts: '!!' repeats the last command, '!n' repeats history entry n.
"""


class InputManager:
    """Parses user input and maintains a command history."""

    def __init__(self, history_size: int = 50) -> None:
        """Create the manager.

        Args:
            history_size: Maximum number of remembered commands.
        """
        self._history: List[str] = []
        self._history_size = history_size

    @property
    def history(self) -> List[str]:
        """Return a copy of the command history."""
        return list(self._history)

    def read_line(self, prompt: str = "> ") -> str:
        """Read one line from standard input.

        Returns ``"quit"`` on end-of-file or keyboard interrupt so that the
        main loop exits cleanly.
        """
        try:
            return input(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return "quit"

    def add_history(self, line: str) -> None:
        """Store a successfully executed command line."""
        self._history.append(line)
        if len(self._history) > self._history_size:
            del self._history[:len(self._history) - self._history_size]

    def resolve_command(self, line: str) -> Tuple[str, List[str]]:
        """Parse a raw input line into ``(command, arguments)``.

        Raises:
            ValueError: If the line is empty, refers to missing history, or
                names an unknown command.
        """
        tokens = line.strip().split()
        if not tokens:
            raise ValueError("Empty command.")
        head = tokens[0].lower()
        args = tokens[1:]

        if head == "!!":
            if not self._history:
                raise ValueError("No previous command in history.")
            return self.resolve_command(self._history[-1])
        if head.startswith("!") and head[1:].isdigit():
            index = int(head[1:])
            if not 1 <= index <= len(self._history):
                raise ValueError(f"History entry {index} does not exist.")
            return self.resolve_command(self._history[index - 1])

        command = COMMAND_ALIASES.get(head, head)
        if command not in KNOWN_COMMANDS:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help'.")
        return command, args

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Convert four tokens into validated integer coordinates.

        Args:
            tokens: Exactly four strings representing integers in 0-800.

        Returns:
            List of four integers ``[rx, ry, cx, cy]``.

        Raises:
            ValueError: On wrong count, non-integer text, or out-of-range value.
        """
        if len(tokens) != 4:
            raise ValueError("Four integers are required: "
                             "restaurant_x restaurant_y customer_x customer_y.")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer.") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"Value {value} is outside the range 0-{MAP_SIZE}.")
            values.append(value)
        return values

    @staticmethod
    def parse_positive_int(tokens: List[str], default: int, maximum: int) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens (may be empty).
            default: Value used when no argument is given.
            maximum: Upper bound for the value.

        Raises:
            ValueError: If the value is not an integer in ``[1, maximum]``.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise ValueError(f"'{tokens[0]}' is not an integer.") from None
        if not 1 <= value <= maximum:
            raise ValueError(f"Value must be between 1 and {maximum}.")
        return value

    @staticmethod
    def parse_optional_path(tokens: List[str], default: str) -> str:
        """Return the first token as a path, or ``default`` if absent."""
        return tokens[0] if tokens else default
