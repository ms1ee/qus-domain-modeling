"""Command parsing, shortcut handling and input validation."""

import logging
from typing import Callable, List, Optional, Tuple

from order_model import COORD_MAX, COORD_MIN, validate_point

try:  # readline enables arrow-key history on platforms that provide it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "s": "start",
    "start": "start",
    "st": "status",
    "status": "status",
    "o": "orders",
    "orders": "orders",
    "r": "riders",
    "riders": "riders",
    "m": "map",
    "map": "map",
    "t": "tick",
    "tick": "tick",
    "sv": "save",
    "save": "save",
    "h": "help",
    "?": "help",
    "help": "help",
    "q": "quit",
    "quit": "quit",
    "e": "exit",
    "exit": "exit",
}

COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


class InputManager:
    """Reads user input, parses commands and validates coordinates.

    Attributes:
        reader: Callable used to read a line (defaults to input()).
        history: Commands entered during this session.
    """

    def __init__(self, reader: Optional[Callable[[str], str]] = None) -> None:
        """Create the input manager.

        Args:
            reader: Optional line reader, mainly for testing or scripting.
        """
        self.reader = reader or input
        self.history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one line from the user and record it in the history.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The raw input line without surrounding whitespace.

        Raises:
            EOFError: If input is closed.
            KeyboardInterrupt: If the user interrupts input.
        """
        line = self.reader(prompt).strip()
        if line:
            self.history.append(line)
        return line

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple (command, args). Command is "" for empty input and
            "unknown" when the name is not recognised (the raw name is kept in args[0]).
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        if name in COMMAND_ALIASES:
            return COMMAND_ALIASES[name], tokens[1:]
        return "unknown", tokens

    @staticmethod
    def _parse_int(raw: str, label: str) -> int:
        """Convert a token to int with a helpful error message."""
        try:
            return int(raw)
        except (TypeError, ValueError):
            raise ValueError(f"{label} must be an integer, got '{raw}'") from None

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Parse and validate four coordinates.

        Args:
            tokens: Exactly four tokens: restaurant_x restaurant_y customer_x customer_y.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = [self._parse_int(tok, label) for tok, label in zip(tokens, COORD_LABELS)]
        for value, label in zip(values, COORD_LABELS):
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"{label} = {value} is out of range ({COORD_MIN}-{COORD_MAX})"
                )
        validate_point(values[0], values[1])
        validate_point(values[2], values[3])
        return values

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask for the four coordinates one by one.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If any entered value is invalid.
        """
        tokens = []
        for label in COORD_LABELS:
            tokens.append(self.read_line(f"  {label} ({COORD_MIN}-{COORD_MAX}): "))
        return self.parse_coordinates(tokens)

    def parse_tick_count(self, args: List[str]) -> int:
        """Parse the optional tick count argument for the tick command.

        Args:
            args: Command arguments.

        Returns:
            Positive number of ticks (default 1).

        Raises:
            ValueError: If the value is not a positive integer or is too large.
        """
        if not args:
            return 1
        count = self._parse_int(args[0], "Tick count")
        if not 1 <= count <= 100000:
            raise ValueError("Tick count must be between 1 and 100000")
        return count
