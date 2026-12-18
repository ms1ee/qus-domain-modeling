"""Command parsing, shortcut resolution, history and input validation."""

import logging
from typing import Callable, List, Optional, Tuple

import grid

try:  # Optional: enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

COORDINATE_LABELS = ("Restaurant X", "Restaurant Y", "Customer X", "Customer Y")

ALIASES = {
    "start": "start",
    "a": "start",
    "new": "start",
    "status": "status",
    "st": "status",
    "s": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "save": "save",
    "w": "save",
    "help": "help",
    "h": "help",
    "?": "help",
    "history": "history",
    "hist": "history",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
    "x": "quit",
}

logger = logging.getLogger(__name__)


class InputManager:
    """Parse and validate user commands and coordinates."""

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        """Create an input manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
        """
        self._input = input_func
        self.history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one line from the user.

        Raises:
            EOFError: When the input stream is closed.
        """
        return self._input(prompt)

    def record(self, line: str) -> None:
        """Store a non-empty command in the session history."""
        text = line.strip()
        if text and (not self.history or self.history[-1] != text):
            self.history.append(text)

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a raw input line into a canonical command and arguments.

        Returns:
            (command, args). An empty line yields ("", []). Unknown words yield
            ("unknown", [word]).
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        command = ALIASES.get(word)
        if command is None:
            return "unknown", [word]
        return command, tokens[1:]

    @staticmethod
    def parse_coordinate(text: str, label: str) -> int:
        """Convert ``text`` to a coordinate integer in the range 0-800.

        Raises:
            ValueError: With a user-facing message when invalid.
        """
        try:
            value = int(str(text).strip())
        except (TypeError, ValueError):
            raise ValueError(f"{label} must be an integer, got {text!r}") from None
        if not 0 <= value <= grid.MAP_SIZE:
            raise ValueError(
                f"{label} must be between 0 and {grid.MAP_SIZE}, got {value}"
            )
        return value

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for the four order coordinates.

        Returns:
            A list of four integers, or None if the user cancels by entering
            an empty line.
        """
        values: List[int] = []
        for label in COORDINATE_LABELS:
            while True:
                raw = self.read_line(f"{label} (0-800, empty to cancel): ").strip()
                if raw == "":
                    return None
                try:
                    values.append(self.parse_coordinate(raw, label))
                    break
                except ValueError as exc:
                    print(f"  Invalid input: {exc}")
        return values
