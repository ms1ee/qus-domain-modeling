"""Command parsing, shortcut resolution, command history and validation."""

import logging
import re
from typing import List, Sequence, Tuple

import constants as c

logger = logging.getLogger(__name__)


class InputError(ValueError):
    """Raised for invalid user input; the message is shown to the user."""


class InputManager:
    """Reads, expands, parses and validates user commands.

    Features:
        * shortcut keys (e.g. ``s`` for ``start``);
        * command history with ``!!`` (repeat last) and ``!n`` (repeat n-th);
        * coordinate validation (integers in the 0-1000 input range).
    """

    COMMANDS = (
        "start", "status", "orders", "riders", "map", "tick", "save",
        "history", "help", "quit", "exit",
    )

    ALIASES = {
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

    def __init__(self, max_history: int = 200) -> None:
        """Create an input manager with an empty history.

        Args:
            max_history: Maximum number of remembered commands.
        """
        self.history: List[str] = []
        self.max_history = max_history

    # History and expansion ------------------------------------------------
    def expand(self, raw: str) -> str:
        """Expand history references ``!!`` and ``!n``.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        text = raw.strip()
        if text == "!!":
            if not self.history:
                raise InputError("No previous command to repeat.")
            return self.history[-1]
        match = re.fullmatch(r"!(\d+)", text)
        if match:
            index = int(match.group(1))
            if not 1 <= index <= len(self.history):
                raise InputError(f"No history entry {index}.")
            return self.history[index - 1]
        return text

    def record(self, text: str) -> None:
        """Append a non-empty command to the history."""
        if not text:
            return
        self.history.append(text)
        if len(self.history) > self.max_history:
            del self.history[: len(self.history) - self.max_history]

    def read(self, prompt: str, reader=input) -> str:
        """Read one line, expand history references and record it.

        Args:
            prompt: Text shown to the user.
            reader: Callable used to read input (injectable for testing).

        Returns:
            The expanded, stripped command text (may be empty).
        """
        raw = reader(prompt)
        text = self.expand(raw)
        self.record(text)
        return text

    # Parsing --------------------------------------------------------------
    def resolve(self, name: str) -> str:
        """Map a shortcut or full command name to its canonical name.

        Raises:
            InputError: If the command is unknown.
        """
        key = name.lower()
        canonical = self.ALIASES.get(key, key)
        if canonical not in self.COMMANDS:
            raise InputError(f"Unknown command '{name}'. Type 'help' for a list.")
        return canonical

    def parse(self, text: str) -> Tuple[str, List[str]]:
        """Split a command line into ``(canonical_name, arguments)``.

        Raises:
            InputError: If the line is empty or the command is unknown.
        """
        parts = text.split()
        if not parts:
            raise InputError("Empty command.")
        return self.resolve(parts[0]), parts[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the 0-1000 input range.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The four coordinates as integers.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer.") from None
            if not c.INPUT_MIN <= value <= c.INPUT_MAX:
                raise InputError(
                    f"{value} is out of range ({c.INPUT_MIN}-{c.INPUT_MAX})."
                )
            values.append(value)
        return values

    @staticmethod
    def parse_count(tokens: Sequence[str], default: int = 1, maximum: int = 1000) -> int:
        """Parse an optional positive integer argument (e.g. ``tick 5``)."""
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer.") from None
        if not 1 <= value <= maximum:
            raise InputError(f"Count must be between 1 and {maximum}.")
        return value
