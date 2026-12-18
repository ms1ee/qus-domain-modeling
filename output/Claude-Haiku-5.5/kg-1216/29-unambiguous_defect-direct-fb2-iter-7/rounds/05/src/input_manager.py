"""Command parsing, shortcut resolution, history and input validation."""

import re
from typing import Callable, List, Optional, Sequence, Tuple

from config import MAP_SIZE

COMMANDS = (
    "start",
    "status",
    "orders",
    "riders",
    "map",
    "tick",
    "save",
    "history",
    "help",
    "quit",
    "exit",
)

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "v": "save",
    "hi": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputManager:
    """Parses user commands and validates coordinate input."""

    def __init__(self) -> None:
        """Create the manager and enable line editing/history if available."""
        self.history: List[str] = []
        try:
            import readline  # noqa: F401  (side effect: line editing and history keys)

            readline.set_history_length(200)
        except ImportError:
            pass

    def read_command(self, prompt: str = "dispatch> ", input_func: Callable[[str], str] = input) -> str:
        """Read one line, strip it and record it in history.

        Raises:
            EOFError, KeyboardInterrupt: Propagated to the caller.
        """
        line = input_func(prompt).strip()
        if line:
            self.history.append(line)
        return line

    def expand_history(self, line: str) -> str:
        """Expand ``!n`` into the n-th history entry (1-based)."""
        match = re.fullmatch(r"!(\d+)", line.strip())
        if not match:
            return line
        index = int(match.group(1))
        if 1 <= index <= len(self.history):
            return self.history[index - 1]
        raise ValueError(f"no history entry {index}")

    @staticmethod
    def resolve_command(word: str) -> Optional[str]:
        """Return the full command name for a word or shortcut, or None."""
        word = word.lower()
        if word in COMMANDS:
            return word
        return SHORTCUTS.get(word)

    def parse(self, line: str) -> Tuple[Optional[str], List[str]]:
        """Split a line into (command, arguments).

        Returns:
            (command_name_or_None, argument_tokens)
        """
        tokens = line.split()
        if not tokens:
            return None, []
        return self.resolve_command(tokens[0]), tokens[1:]

    @staticmethod
    def parse_int(value: str, name: str, low: int, high: int) -> int:
        """Parse an integer within [low, high] with a descriptive error.

        Raises:
            ValueError: If the value is not an integer or out of range.
        """
        try:
            number = int(value)
        except ValueError:
            raise ValueError(f"{name} must be an integer, got '{value}'") from None
        if not low <= number <= high:
            raise ValueError(f"{name} must be between {low} and {high}, got {number}")
        return number

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse four coordinates: restaurant_x restaurant_y customer_x customer_y.

        Commas or spaces may separate values.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        parts = " ".join(tokens).replace(",", " ").split()
        if len(parts) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y, "
                f"got {len(parts)}"
            )
        names = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
        return [
            InputManager.parse_int(part, name, 0, MAP_SIZE)
            for part, name in zip(parts, names)
        ]

    def prompt_coordinates(self, input_func: Callable[[str], str] = input) -> List[int]:
        """Interactively ask for the four coordinates, retrying on bad input."""
        labels = ("Restaurant X", "Restaurant Y", "Customer X", "Customer Y")
        values: List[int] = []
        for label in labels:
            while True:
                raw = input_func(f"  {label} (0-{MAP_SIZE}): ").strip()
                try:
                    values.append(self.parse_int(raw, label, 0, MAP_SIZE))
                    break
                except ValueError as exc:
                    print(f"  Invalid input: {exc}")
        return values
