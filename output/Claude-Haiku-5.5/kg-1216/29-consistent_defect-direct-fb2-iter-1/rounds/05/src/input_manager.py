"""Command parsing, shortcut handling, history and input validation."""

import logging
import re

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 1000
COORD_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]

COMMANDS = {"start", "status", "orders", "riders", "map", "tick",
            "save", "history", "help", "quit"}

ALIASES = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "h": "history",
    "?": "help",
    "q": "quit",
    "exit": "quit",
}


class InputError(ValueError):
    """Raised when user input cannot be parsed or fails validation."""


def _parse_coordinate(token: str, label: str) -> int:
    """Convert a token to an integer coordinate in the accepted range.

    Raises:
        InputError: If the token is not an integer or is out of range.
    """
    try:
        value = int(token)
    except (TypeError, ValueError):
        raise InputError(f"{label} must be an integer, got '{token}'")
    if not COORD_MIN <= value <= COORD_MAX:
        raise InputError(f"{label} must be between {COORD_MIN} and {COORD_MAX}, got {value}")
    return value


class InputManager:
    """Reads, normalises and validates user commands."""

    def __init__(self, input_func=None):
        """Create the manager.

        Args:
            input_func: Callable used to read a line (defaults to built-in input).
        """
        self._input = input_func or input
        self.history = []
        try:
            import readline  # noqa: F401  (enables arrow-key history where available)
        except ImportError:
            logger.debug("readline not available; command history limited to 'history' command")

    def read_command(self, prompt: str = "> ") -> str:
        """Read one line, expanding '!!' to the previous command.

        Returns:
            The command line (may be empty).

        Raises:
            InputError: If '!!' is used with no previous command.
        """
        line = self._input(prompt).strip()
        if line == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            line = self.history[-1]
            print(f"Repeating: {line}")
        if line:
            self.history.append(line)
        return line

    def parse_line(self, line: str):
        """Split a command line into a canonical command name and arguments.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("empty command")
        raw = tokens[0].lower()
        command = ALIASES.get(raw, raw)
        if command not in COMMANDS:
            raise InputError(f"unknown command '{raw}'. Type 'help' for the command list.")
        return command, tokens[1:]

    def parse_coordinates(self, tokens) -> list:
        """Validate four integer coordinates given as command arguments.

        Tokens may be separated by spaces or commas.

        Returns:
            List ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: If the count, type or range is invalid.
        """
        parts = []
        for token in tokens:
            parts.extend(piece for piece in re.split(r"[,\s]+", token) if piece)
        if len(parts) != 4:
            raise InputError(f"expected 4 coordinates (restaurant x y, customer x y), got {len(parts)}")
        return [_parse_coordinate(part, label) for part, label in zip(parts, COORD_LABELS)]

    def prompt_coordinates(self) -> list:
        """Interactively ask for the four coordinates with validation and retry.

        Typing 'cancel' aborts the order entry.

        Returns:
            List ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: If the user cancels.
        """
        values = []
        for label in COORD_LABELS:
            while True:
                raw = self._input(f"{label} [{COORD_MIN}-{COORD_MAX}] (or 'cancel'): ").strip()
                if raw.lower() in ("cancel", "q"):
                    raise InputError("order entry cancelled")
                try:
                    values.append(_parse_coordinate(raw, label))
                    break
                except InputError as exc:
                    print(f"Invalid input: {exc}. Please try again.")
        return values

    def parse_positive_count(self, tokens, default: int, maximum: int) -> int:
        """Parse an optional positive integer argument within ``[1, maximum]``."""
        if not tokens:
            return default
        if len(tokens) > 1:
            raise InputError("too many arguments")
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer")
        if not 1 <= value <= maximum:
            raise InputError(f"value must be between 1 and {maximum}")
        return value
