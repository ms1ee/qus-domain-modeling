"""Command parsing, shortcut resolution, history and input validation."""

import logging
from typing import List, Tuple

from path_planner import validate_coordinate

logger = logging.getLogger(__name__)

MAX_HISTORY = 500

COMMAND_ALIASES = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "a": "start",
    "w": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "quit",
    "exit": "quit",
}

COORDINATE_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


class InputManager:
    """Reads and validates user commands.

    Attributes:
        command_history: Previously entered command lines, oldest first.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.command_history: List[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line from standard input.

        Returns "quit" on end-of-file or Ctrl+C so the program exits cleanly.

        Args:
            prompt: Prompt text to display.

        Returns:
            The entered line without surrounding whitespace.
        """
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return "quit"

    def record(self, line: str) -> None:
        """Append a command to the history, bounded by ``MAX_HISTORY``.

        Args:
            line: Command line to record.
        """
        self.command_history.append(line.strip())
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[0]

    def expand(self, line: str) -> str:
        """Resolve the ``!!`` shortcut to the previous command.

        Args:
            line: Raw input line.

        Returns:
            The expanded command line.

        Raises:
            ValueError: If ``!!`` is used with an empty history.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.command_history:
                raise ValueError("no previous command to repeat")
            return self.command_history[-1]
        return stripped

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and arguments.

        Commas are treated as spaces so ``start 1,2,3,4`` works.

        Args:
            line: Command line.

        Returns:
            Tuple of (canonical command name, argument tokens). The command
            name is an empty string for blank lines.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        return COMMAND_ALIASES.get(word, word), tokens[1:]

    @staticmethod
    def parse_order_coordinates(tokens: List[str]) -> List[int]:
        """Validate the four order coordinate tokens.

        Args:
            tokens: Expected to hold restaurant x, restaurant y,
                customer x and customer y.

        Returns:
            The four validated integers.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integer coordinates (restaurant x y, customer x y), got {len(tokens)}"
            )
        values: List[int] = []
        for name, token in zip(COORDINATE_NAMES, tokens):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"{name} must be an integer, got {token!r}") from None
            values.append(validate_coordinate(value, name))
        return values

    @staticmethod
    def parse_count(tokens: List[str], default: int, maximum: int) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens (only the first is used).
            default: Value when no argument is given.
            maximum: Largest accepted value.

        Returns:
            The parsed count.

        Raises:
            ValueError: If the value is not a positive integer within limits.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise ValueError(f"expected an integer, got {tokens[0]!r}") from None
        if not 1 <= value <= maximum:
            raise ValueError(f"count must be between 1 and {maximum}")
        return value
