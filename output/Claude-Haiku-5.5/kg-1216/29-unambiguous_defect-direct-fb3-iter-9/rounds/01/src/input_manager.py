"""Command parsing, shortcut handling, validation and line input."""

import logging
from typing import Callable, List, Optional, Tuple

from grid import MAP_SIZE

logger = logging.getLogger("dispatch.input")

MIN_COORD = 0
MAX_COORD = MAP_SIZE
COORD_NAMES = ("restaurant x", "restaurant y", "customer x", "customer y")

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "history": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputError(ValueError):
    """Raised when user input cannot be parsed or fails validation."""


class InputManager:
    """Reads commands, keeps history and validates user input.

    Attributes:
        history: Accepted command lines, oldest first (read-only copy).
    """

    def __init__(self, history_limit: int = 100,
                 reader: Optional[Callable[[str], str]] = None) -> None:
        """Create an input manager.

        Args:
            history_limit: Maximum number of remembered command lines.
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._history: List[str] = []
        self._history_limit = history_limit
        self._reader = reader or input
        self._setup_readline()

    def _setup_readline(self) -> None:
        """Enable arrow-key history when the readline module is available."""
        try:
            import readline  # noqa: F401  (side effect: line editing)
        except ImportError:
            logger.debug("readline not available; arrow-key history disabled")
            return
        readline.set_history_length(self._history_limit)

    @property
    def history(self) -> List[str]:
        """Copy of the remembered command lines."""
        return list(self._history)

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line from the user, stripped of surrounding whitespace.

        Args:
            prompt: Prompt string displayed before reading.

        Returns:
            The entered text (may be empty).
        """
        line = self._reader(prompt).strip()
        if line:
            self._history.append(line)
            if len(self._history) > self._history_limit:
                del self._history[:len(self._history) - self._history_limit]
        return line

    def last_command(self) -> Optional[str]:
        """Return the most recent command, ignoring the '!!' shortcut itself."""
        for entry in reversed(self._history):
            if entry != "!!":
                return entry
        return None

    def resolve_shortcut(self, line: str) -> str:
        """Expand the '!!' shortcut into the previous command line.

        Args:
            line: Raw input line.

        Returns:
            The expanded line.

        Raises:
            InputError: If '!!' is used with no previous command.
        """
        if line.strip() == "!!":
            previous = self.last_command()
            if previous is None:
                raise InputError("no previous command to repeat")
            return previous
        return line

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a line into a canonical command name and its arguments.

        Args:
            line: Input line.

        Returns:
            Tuple ``(command, arguments)``; command is "" for blank input.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        command = COMMAND_ALIASES.get(tokens[0].lower())
        if command is None:
            raise InputError(
                f"unknown command '{tokens[0]}'. Type 'help' for the list.")
        return command, tokens[1:]

    @staticmethod
    def parse_int(text: str, name: str) -> int:
        """Parse an integer token.

        Args:
            text: Token to parse.
            name: Field name used in error messages.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the token is not an integer.
        """
        try:
            return int(text)
        except ValueError:
            raise InputError(f"{name} must be an integer, got '{text}'") from None

    @staticmethod
    def validate_coordinate(value: int, name: str) -> int:
        """Check that a coordinate lies within the map bounds.

        Args:
            value: Coordinate value.
            name: Field name used in error messages.

        Returns:
            The unchanged value.

        Raises:
            InputError: If the value is outside 0-800.
        """
        if not MIN_COORD <= value <= MAX_COORD:
            raise InputError(
                f"{name} must be between {MIN_COORD} and {MAX_COORD}, "
                f"got {value}")
        return value

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Parse and validate the four order coordinates.

        Args:
            tokens: Exactly four tokens: restaurant x/y then customer x/y.

        Returns:
            List of four validated integers.

        Raises:
            InputError: On wrong token count, non-integer or out-of-range
                values.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        values = []
        for token, name in zip(tokens, COORD_NAMES):
            value = self.parse_int(token, name)
            values.append(self.validate_coordinate(value, name))
        return values

    def parse_tick_count(self, tokens: List[str]) -> int:
        """Parse the optional tick count argument of the 'tick' command.

        Args:
            tokens: Remaining command tokens.

        Returns:
            Number of ticks to advance (1 when omitted), between 1 and 10000.

        Raises:
            InputError: If the count is not a valid integer in range.
        """
        if not tokens:
            return 1
        count = self.parse_int(tokens[0], "tick count")
        if not 1 <= count <= 10000:
            raise InputError("tick count must be between 1 and 10000")
        return count
