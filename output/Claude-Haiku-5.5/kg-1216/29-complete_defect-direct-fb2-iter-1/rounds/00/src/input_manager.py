"""Command parsing, shortcut resolution, and input validation."""

import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)

MIN_COORD = 0
MAX_COORD = 800

COMMANDS = {
    "start", "status", "orders", "riders", "map", "tick",
    "save", "history", "help", "quit", "exit",
}

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "hi": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class CommandError(Exception):
    """Raised for invalid user input; message is shown to the user."""


class InputManager:
    """Handles reading, parsing, validating, and recording user commands."""

    def __init__(self, history_limit: int = 100) -> None:
        """Create the input manager.

        Args:
            history_limit: Maximum number of commands kept in history.
        """
        self.history: List[str] = []
        self.history_limit = history_limit
        self._enable_line_history()

    @staticmethod
    def _enable_line_history() -> None:
        """Enable arrow-key line history when readline is available."""
        try:
            import readline  # noqa: F401  (side effect: line editing)
        except ImportError:
            logger.debug("readline not available; history arrows disabled")

    @staticmethod
    def read_line(prompt: str) -> str:
        """Read one line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped input line.

        Raises:
            EOFError: When input is closed.
        """
        return input(prompt).strip()

    def record(self, line: str) -> None:
        """Store a command in the history buffer.

        Args:
            line: Raw command line.
        """
        if not line:
            return
        self.history.append(line)
        if len(self.history) > self.history_limit:
            del self.history[0]

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple (command_name, argument_tokens).

        Raises:
            CommandError: If the line is empty or the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise CommandError("Empty command. Type 'help' for commands.")
        raw = tokens[0].lower()
        command = SHORTCUTS.get(raw, raw)
        if command not in COMMANDS:
            raise CommandError(
                f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
        return command, tokens[1:]

    @staticmethod
    def validate_coordinate(value: int) -> int:
        """Check a single coordinate is within the map.

        Args:
            value: Integer coordinate.

        Returns:
            The same value.

        Raises:
            CommandError: If the value is outside 0-800.
        """
        if not MIN_COORD <= value <= MAX_COORD:
            raise CommandError(
                f"Coordinate {value} is out of range "
                f"{MIN_COORD}-{MAX_COORD}")
        return value

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Parse and validate four coordinates.

        Args:
            tokens: Tokens in the order restaurant_x, restaurant_y,
                customer_x, customer_y.

        Returns:
            List of four validated integers.

        Raises:
            CommandError: On wrong count, non-integer, or out-of-range input.
        """
        if len(tokens) != 4:
            raise CommandError(
                "Expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise CommandError(f"'{token}' is not an integer")
            values.append(self.validate_coordinate(value))
        return values

    def parse_count(self, tokens: List[str], default: int = 1,
                    maximum: int = 10000) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens.
            default: Value used when no argument is given.
            maximum: Upper bound for the value.

        Returns:
            Parsed count.

        Raises:
            CommandError: If the argument is not a positive integer in range.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise CommandError(f"'{tokens[0]}' is not an integer")
        if not 1 <= value <= maximum:
            raise CommandError(f"Count must be between 1 and {maximum}")
        return value
