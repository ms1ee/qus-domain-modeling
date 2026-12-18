"""Command parsing, shortcut expansion, history and input validation."""

import logging
from typing import Callable, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 1000
MAX_TICKS = 10000

COMMANDS = (
    "start",
    "status",
    "orders",
    "riders",
    "map",
    "tick",
    "history",
    "help",
    "quit",
    "exit",
)

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "history",
    "?": "help",
    "q": "quit",
    "e": "exit",
}


class CommandError(ValueError):
    """Raised when a command line cannot be parsed or executed."""


class InputManager:
    """Reads and validates user commands, keeping a command history."""

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        """Create an input manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
        """
        self._input = input_func
        self.history: List[str] = []

    def read_command(self, prompt: str = "dispatch> ") -> Optional[Tuple[str, List[str]]]:
        """Read one command line and parse it.

        Supports shortcut aliases (e.g. 's' for start), '!!' to repeat the
        last command, and '!N' to repeat history entry N.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            (command, arguments) or None for an empty line.

        Raises:
            CommandError: If the command is unknown or history reference is invalid.
            EOFError: If input is closed.
        """
        raw = self._input(prompt).strip()
        if not raw:
            return None
        line = self._expand_history(raw)
        self.history.append(line)
        tokens = line.split()
        name = ALIASES.get(tokens[0].lower(), tokens[0].lower())
        if name not in COMMANDS:
            raise CommandError(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
        return name, tokens[1:]

    def _expand_history(self, raw: str) -> str:
        """Expand '!!' and '!N' references into a concrete command line."""
        if raw == "!!":
            if not self.history:
                raise CommandError("No previous command to repeat.")
            return self.history[-1]
        if raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise CommandError(f"History entry {index} does not exist.")
            return self.history[index - 1]
        return raw

    @staticmethod
    def parse_int_in_range(token: str, low: int = COORD_MIN, high: int = COORD_MAX) -> int:
        """Parse a token as an integer within [low, high].

        Raises:
            CommandError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except (TypeError, ValueError):
            raise CommandError(f"'{token}' is not an integer.") from None
        if not low <= value <= high:
            raise CommandError(f"Value {value} is out of range {low}-{high}.")
        return value

    @classmethod
    def parse_coordinates(cls, tokens: Sequence[str]) -> List[int]:
        """Parse exactly four coordinates: restaurant x/y, customer x/y.

        Raises:
            CommandError: If the count is wrong or any value is invalid.
        """
        if len(tokens) != 4:
            raise CommandError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y."
            )
        return [cls.parse_int_in_range(tok) for tok in tokens]

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for the four order coordinates.

        Returns:
            The four integers, or None if the user typed 'cancel'.
        """
        labels = ["restaurant x", "restaurant y", "customer x", "customer y"]
        values: List[int] = []
        for label in labels:
            while True:
                raw = self._input(f"  {label} (0-{COORD_MAX}, 'cancel' to abort): ").strip()
                if raw.lower() == "cancel":
                    return None
                try:
                    values.append(self.parse_int_in_range(raw))
                    break
                except CommandError as exc:
                    print(f"  Invalid input: {exc} Please try again.")
        return values

    @staticmethod
    def parse_tick_count(args: Sequence[str]) -> int:
        """Parse the optional tick count argument for the 'tick' command.

        Raises:
            CommandError: If the value is not a positive integer within limits.
        """
        if not args:
            return 1
        if len(args) > 1:
            raise CommandError("Usage: tick [n]")
        try:
            value = int(args[0])
        except ValueError:
            raise CommandError(f"'{args[0]}' is not an integer.") from None
        if not 1 <= value <= MAX_TICKS:
            raise CommandError(f"Tick count must be between 1 and {MAX_TICKS}.")
        return value
