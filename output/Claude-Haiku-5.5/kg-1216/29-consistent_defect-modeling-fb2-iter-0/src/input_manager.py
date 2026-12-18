"""Command parsing and input validation for the dispatch simulator.

Supports named commands, single-letter shortcuts, and command history with
'!!' to repeat the previous command.
"""

import logging
from typing import Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

MIN_COORD = 0
MAX_COORD = 800

COMMAND_ALIASES: Dict[str, str] = {
    "s": "start",
    "t": "tick",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "v": "save",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

ORDER_LABELS = ("Restaurant X", "Restaurant Y", "Customer X", "Customer Y")


class InputManager:
    """Reads, normalizes and validates user commands.

    Attributes:
        command_history: Non-empty commands entered so far, oldest first.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty command history."""
        self.command_history: List[str] = []

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read one line from the user, expanding '!!' to the previous command.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped command line (may be empty).

        Raises:
            ValueError: If '!!' is used with empty history.
        """
        raw = input(prompt).strip()
        if raw == "!!":
            if not self.command_history:
                raise ValueError("No previous command to repeat.")
            raw = self.command_history[-1]
        if raw:
            self.command_history.append(raw)
        return raw

    @staticmethod
    def resolve(raw: str) -> Tuple[str, List[str]]:
        """Split a raw command line into a canonical command name and arguments.

        Args:
            raw: Raw command line.

        Returns:
            Tuple (command_name, arguments). The name is "" for empty input.
        """
        parts = raw.split()
        if not parts:
            return "", []
        name = parts[0].lower()
        name = COMMAND_ALIASES.get(name, name)
        return name, parts[1:]

    @staticmethod
    def parse_coordinate(text: str, label: str = "Coordinate") -> int:
        """Validate and convert one coordinate string.

        Args:
            text: Text to convert.
            label: Name used in error messages.

        Returns:
            Integer coordinate in [0, 800].

        Raises:
            ValueError: If the text is not an integer or is out of range.
        """
        try:
            value = int(text)
        except (TypeError, ValueError):
            raise ValueError(f"{label} must be an integer, got '{text}'.") from None
        if not MIN_COORD <= value <= MAX_COORD:
            raise ValueError(f"{label} must be between {MIN_COORD} and {MAX_COORD}, got {value}.")
        return value

    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Validate exactly four order coordinates.

        Args:
            tokens: Four strings [restaurant_x, restaurant_y, customer_x, customer_y].

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count is wrong or any value is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(f"Expected 4 coordinates, got {len(tokens)}.")
        return [self.parse_coordinate(tok, ORDER_LABELS[i]) for i, tok in enumerate(tokens)]

    def read_order_coordinates(self) -> Optional[List[int]]:
        """Prompt the user for the four order coordinates, retrying on invalid input.

        Typing 'cancel' at any prompt aborts the order.

        Returns:
            List of four validated integers, or None if cancelled.
        """
        values: List[int] = []
        for label in ORDER_LABELS:
            while True:
                raw = input(f"{label} ({MIN_COORD}-{MAX_COORD}, or 'cancel'): ").strip()
                if raw.lower() == "cancel":
                    return None
                try:
                    values.append(self.parse_coordinate(raw, label))
                    break
                except ValueError as exc:
                    print(f"Invalid input: {exc}")
        return values
