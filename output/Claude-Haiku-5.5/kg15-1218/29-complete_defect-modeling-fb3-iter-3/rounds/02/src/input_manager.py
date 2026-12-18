"""Command parsing, shortcut keys, history and input validation."""

import logging
from dataclasses import dataclass, field
from typing import Callable, List

from grid import MAP_SIZE

try:  # readline gives arrow-key history on platforms that provide it
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "e": "exit",
}


@dataclass
class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name (empty for a blank line).
        arguments: Remaining tokens of the line.
    """

    name: str
    arguments: List[str] = field(default_factory=list)


class InputManager:
    """Reads, records and parses user commands."""

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create the input manager.

        Args:
            reader: Function used to read one line (defaults to ``input``).
        """
        self._reader = reader
        self.history: List[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read one line, expanding ``!n`` history references.

        Args:
            prompt: Prompt shown to the user.

        Returns:
            The stripped line that was entered.

        Raises:
            ValueError: If a history reference is invalid.
            EOFError: At end of input.
        """
        raw = self._reader(prompt).strip()
        if raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"no history entry {index}")
            raw = self.history[index - 1]
        if raw:
            self.history.append(raw)
        return raw

    @staticmethod
    def parse(line: str) -> Command:
        """Parse a line into a :class:`Command`.

        Args:
            line: Raw input line.

        Returns:
            The parsed command; the name is empty for blank input.
        """
        tokens = line.strip().split()
        if not tokens:
            return Command("", [])
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        return Command(name, tokens[1:])

    @staticmethod
    def parse_coordinates(values: List[str]) -> List[int]:
        """Validate four integer coordinates.

        Args:
            values: Tokens ``restaurant_x restaurant_y customer_x customer_y``.

        Returns:
            List of four integers in the range 0-800.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(values) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        result: List[int] = []
        labels = ("restaurant x", "restaurant y", "customer x", "customer y")
        for label, raw in zip(labels, values):
            try:
                value = int(raw)
            except ValueError:
                raise ValueError(f"{label} '{raw}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"{label} {value} is out of range 0-{MAP_SIZE}")
            result.append(value)
        return result
