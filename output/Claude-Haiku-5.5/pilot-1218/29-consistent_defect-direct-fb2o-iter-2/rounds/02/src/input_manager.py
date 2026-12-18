"""Command parsing, input validation, shortcuts, and command history."""

import logging
from typing import List, Optional, Sequence, Tuple

try:  # readline is optional and unavailable on some platforms
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 1000

COMMAND_ALIASES = {
    "start": "start", "n": "start", "new": "start",
    "status": "status", "s": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick", "next": "tick",
    "help": "help", "h": "help", "?": "help",
    "history": "history",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads, validates, and parses user commands."""

    def __init__(self, max_history: int = 100) -> None:
        """Create the input manager.

        Args:
            max_history: Maximum number of commands kept in history.
        """
        self.max_history = max_history
        self.history: List[str] = []

    def read_command(self, prompt: str = "> ") -> str:
        """Read one line of input from the user.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped input line.

        Raises:
            EOFError: If input is closed.
        """
        return input(prompt).strip()

    def record(self, line: str) -> None:
        """Add a command to the history.

        Args:
            line: Command line to record.
        """
        if not line:
            return
        self.history.append(line)
        if len(self.history) > self.max_history:
            del self.history[0:len(self.history) - self.max_history]
        if readline is not None:  # pragma: no cover - interactive only
            try:
                readline.add_history(line)
            except Exception:
                logger.debug("readline history unavailable")

    def expand(self, line: str) -> str:
        """Expand history shortcuts ``!!`` and ``!N``.

        Args:
            line: Raw input line.

        Returns:
            The expanded command line.

        Raises:
            InputError: If the history reference is invalid.
        """
        if line == "!!":
            if not self.history:
                raise InputError("No previous command in history")
            return self.history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"History entry {index} does not exist")
            return self.history[index - 1]
        return line

    @staticmethod
    def parse(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and its arguments.

        Args:
            line: Command line, e.g. ``"start 100 200 300 400"``.

        Returns:
            Tuple ``(command, args)``. The command is empty if the line is blank.
        """
        parts = line.split()
        if not parts:
            return "", []
        name = parts[0].lower()
        return COMMAND_ALIASES.get(name, name), parts[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Tokens may be separated by spaces or commas.

        Args:
            tokens: Raw tokens or strings containing the coordinates.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: If the count, type, or range of a value is invalid.
        """
        text = " ".join(tokens).replace(",", " ")
        parts = text.split()
        if len(parts) != 4:
            raise InputError(
                f"expected 4 coordinates (restaurant x y, customer x y), "
                f"got {len(parts)}")
        values: List[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise InputError(f"'{part}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(
                    f"coordinate {value} is outside the range "
                    f"{COORD_MIN}-{COORD_MAX}")
            values.append(value)
        return values

    @staticmethod
    def parse_optional_int(tokens: Sequence[str], default: int,
                           minimum: int, maximum: int) -> int:
        """Parse an optional integer argument with bounds.

        Args:
            tokens: Argument tokens; the first one is used if present.
            default: Value used when no token is supplied.
            minimum: Smallest allowed value.
            maximum: Largest allowed value.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the token is not an integer or is out of bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer") from None
        if not minimum <= value <= maximum:
            raise InputError(f"value {value} must be between {minimum} "
                             f"and {maximum}")
        return value
