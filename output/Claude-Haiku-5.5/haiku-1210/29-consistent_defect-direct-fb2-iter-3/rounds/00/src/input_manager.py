"""Command parsing, shortcut resolution, history and input validation."""

from __future__ import annotations

import logging
import re
from typing import Callable, List, Optional, Sequence, Tuple

logger = logging.getLogger("dispatch.input")

COORD_MIN = 0
COORD_MAX = 1000
TICK_MAX = 1000
MAX_HISTORY = 100
COORD_NAMES = ("restaurant x", "restaurant y", "customer x", "customer y")

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
    "hist": "history",
}


class ValidationError(ValueError):
    """Raised when user input cannot be parsed or is out of range."""


def _tokenize(line: str) -> List[str]:
    """Split a command line on whitespace and commas, ignoring brackets.

    Args:
        line: Raw user input.

    Returns:
        List of non-empty tokens.
    """
    return [token for token in re.split(r"[\s,\[\]]+", line.strip()) if token]


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        history: Previously executed command lines (most recent last).
    """

    def __init__(self, prompt: str = "dispatch> ",
                 input_func: Optional[Callable[[str], str]] = None) -> None:
        """Create an input manager.

        Args:
            prompt: Prompt shown before each command.
            input_func: Function used to read a line (defaults to ``input``).
        """
        self.prompt = prompt
        self._input = input_func or input
        self.history: List[str] = []
        self._enable_readline()

    @staticmethod
    def _enable_readline() -> None:
        """Enable line editing and up/down history when readline is available."""
        try:
            import readline  # noqa: F401  (side effect: line editing)
        except ImportError:
            pass

    def read_line(self) -> str:
        """Read one raw line from the user.

        Returns:
            The entered line, or 'quit' on end-of-file or Ctrl+C.
        """
        try:
            return self._input(self.prompt)
        except EOFError:
            return "quit"
        except KeyboardInterrupt:
            print()
            return "quit"

    def record(self, line: str) -> None:
        """Add a command line to the history.

        Args:
            line: Normalized command line.
        """
        if not line.strip():
            return
        self.history.append(line.strip())
        if len(self.history) > MAX_HISTORY:
            del self.history[: len(self.history) - MAX_HISTORY]

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Parse a raw line into a canonical command name and arguments.

        Supports shortcut aliases (see ``ALIASES``) and '!!' to repeat the
        previous command.

        Args:
            line: Raw user input.

        Returns:
            Tuple of (command name, argument tokens). The command is an empty
            string for blank input.

        Raises:
            ValidationError: If '!!' is used with empty history.
        """
        tokens = _tokenize(line)
        if not tokens:
            return "", []
        if tokens[0] == "!!":
            if not self.history:
                raise ValidationError("no previous command to repeat")
            tokens = _tokenize(self.history[-1])
        head = tokens[0].lower()
        command = ALIASES.get(head, head)
        self.record(" ".join([command] + tokens[1:]))
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates.

        Args:
            tokens: [restaurant_x, restaurant_y, customer_x, customer_y].

        Returns:
            The four coordinates as integers.

        Raises:
            ValidationError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValidationError(
                f"expected 4 integer coordinates (restaurant x y, customer x y), got {len(tokens)}"
            )
        values: List[int] = []
        for name, token in zip(COORD_NAMES, tokens):
            try:
                value = int(token)
            except ValueError:
                raise ValidationError(f"{name} must be an integer, got '{token}'") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValidationError(
                    f"{name} must be between {COORD_MIN} and {COORD_MAX}, got {value}"
                )
            values.append(value)
        return values

    def prompt_coordinates(self, output: Callable[[str], None]) -> Optional[List[int]]:
        """Interactively ask for the four coordinates until valid or cancelled.

        Args:
            output: Function used to print messages.

        Returns:
            Validated coordinates, or None if the user cancels.
        """
        output("Enter restaurant x, restaurant y, customer x, customer y "
               f"(0-{COORD_MAX}), or 'cancel':")
        while True:
            line = self.read_line()
            tokens = _tokenize(line)
            if not tokens:
                continue
            if tokens[0].lower() in ("cancel", "c", "quit", "exit", "q", "x"):
                return None
            try:
                return self.parse_coordinates(tokens)
            except ValidationError as exc:
                output(f"Invalid input: {exc}. Try again or type 'cancel'.")

    @staticmethod
    def parse_tick_count(tokens: Sequence[str]) -> int:
        """Parse the optional tick count argument of the 'tick' command.

        Args:
            tokens: Argument tokens (may be empty).

        Returns:
            Number of ticks (default 1).

        Raises:
            ValidationError: If the value is not an integer in 1..1000.
        """
        if not tokens:
            return 1
        if len(tokens) > 1:
            raise ValidationError("tick accepts at most one argument")
        try:
            count = int(tokens[0])
        except ValueError:
            raise ValidationError(f"tick count must be an integer, got '{tokens[0]}'") from None
        if not 1 <= count <= TICK_MAX:
            raise ValidationError(f"tick count must be between 1 and {TICK_MAX}")
        return count
