"""Command parsing, shortcut handling, history and input validation."""

import logging
from typing import List, Optional, Tuple

try:  # Enables line editing and history where readline is available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)


class InputError(ValueError):
    """Raised for invalid user input."""


class InputCancelled(Exception):
    """Raised when the user cancels an interactive prompt."""


class InputManager:
    """Parses user commands and validates coordinate input."""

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
    COORD_MIN = 0
    COORD_MAX = 1000
    COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")

    def __init__(self) -> None:
        """Create the input manager with an empty command history."""
        self.history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one line from standard input and record it in history.

        Args:
            prompt: Prompt text.

        Returns:
            The raw input line.
        """
        line = input(prompt)
        if line.strip():
            self.history.append(line.strip())
        return line

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw user input.

        Returns:
            Tuple of (command name, argument tokens). The command name is an
            empty string for blank input.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        name = self.SHORTCUTS.get(name, name)
        if name not in self.COMMANDS:
            raise InputError(f"unknown command {tokens[0]!r}; type 'help' for a list")
        return name, tokens[1:]

    def parse_int(self, raw: str, label: str = "value") -> int:
        """Parse and range-check a single coordinate.

        Args:
            raw: Text to parse.
            label: Name used in error messages.

        Returns:
            The integer value.

        Raises:
            InputError: If the text is not an integer or is out of range.
        """
        try:
            value = int(raw)
        except (TypeError, ValueError):
            raise InputError(f"{label} must be an integer, got {raw!r}") from None
        if not self.COORD_MIN <= value <= self.COORD_MAX:
            raise InputError(
                f"{label} must be between {self.COORD_MIN} and {self.COORD_MAX}, got {value}"
            )
        return value

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Exactly four tokens: rx ry cx cy.

        Returns:
            List of four validated integers.

        Raises:
            InputError: If the count or values are invalid.
        """
        if len(tokens) != 4:
            raise InputError("expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
        return [self.parse_int(tok, label) for tok, label in zip(tokens, self.COORD_LABELS)]

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask for the four coordinates, re-prompting on error.

        Returns:
            List of four validated integers.

        Raises:
            InputCancelled: If the user types 'cancel'.
        """
        values: List[int] = []
        for label in self.COORD_LABELS:
            while True:
                raw = self.read_line(f"  {label} ({self.COORD_MIN}-{self.COORD_MAX}): ").strip()
                if raw.lower() in ("cancel", "c"):
                    raise InputCancelled("order entry cancelled")
                try:
                    values.append(self.parse_int(raw, label))
                    break
                except InputError as exc:
                    print(f"Invalid input: {exc}")
        return values

    def parse_positive_int(self, tokens: List[str], default: int, maximum: int) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens (may be empty).
            default: Value used when no argument is given.
            maximum: Upper bound.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the value is not a positive integer within bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"expected a positive integer, got {tokens[0]!r}") from None
        if value < 1 or value > maximum:
            raise InputError(f"value must be between 1 and {maximum}")
        return value
