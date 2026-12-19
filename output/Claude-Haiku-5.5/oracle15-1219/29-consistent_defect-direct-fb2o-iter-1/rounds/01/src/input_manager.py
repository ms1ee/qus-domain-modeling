"""Command parsing, shortcut resolution, history and input validation."""

import logging
from typing import Callable, List, Optional, Tuple

from order import validate_coordinates

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "tick": "tick", "t": "tick",
    "map": "map", "m": "map",
    "save": "save", "w": "save",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

MAX_HISTORY = 100


class InputManager:
    """Reads lines from the user, resolves commands and keeps history."""

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create an input manager.

        Args:
            reader: Function used to read one line (defaults to ``input``).
                Tests may pass a custom callable.
        """
        self._reader = reader
        self._history: List[str] = []

    @property
    def history(self) -> List[str]:
        """A copy of the command history (oldest first)."""
        return list(self._history)

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one raw line from the user."""
        return self._reader(prompt)

    def record(self, text: str) -> None:
        """Append a command to the history, bounded by MAX_HISTORY."""
        self._history.append(text)
        if len(self._history) > MAX_HISTORY:
            del self._history[0]

    def resolve_line(self, line: str) -> Tuple[Optional[str], List[str], str]:
        """Parse a raw line into (command, arguments, resolved_text).

        Supports ``!!`` (repeat last command) and ``!n`` (re-run history item n,
        1-based) in addition to command aliases.

        Raises:
            ValueError: For unknown commands or invalid history references.
        """
        text = line.strip()
        if not text:
            return None, [], ""
        if text == "!!":
            if not self._history:
                raise ValueError("No previous command to repeat.")
            text = self._history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self._history):
                raise ValueError(f"No history entry {index}.")
            text = self._history[index - 1]

        tokens = text.split()
        word = tokens[0].lower()
        args = tokens[1:]
        if word not in COMMAND_ALIASES:
            raise ValueError(f"Unknown command '{word}'. Type 'help' for a list.")
        return COMMAND_ALIASES[word], args, text

    def prompt_coordinates(self) -> List[int]:
        """Ask the user for the four coordinates of an order.

        Raises:
            ValueError: If the input is invalid.
        """
        line = self.read_line("Enter restaurant_x restaurant_y customer_x customer_y: ")
        return validate_coordinates(line.split())

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four coordinate tokens (integers within 0-1000)."""
        return validate_coordinates(tokens)
