"""Command parsing, shortcuts, history and input validation."""

import re
from typing import Callable, List, Optional, Tuple

HISTORY_LIMIT = 100


class InputManager:
    """Parses user input lines into commands and validates coordinates."""

    SHORTCUTS = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "h": "help",
        "?": "help",
        "q": "quit",
        "e": "exit",
    }
    COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
                "history", "help", "quit", "exit")
    COORD_MIN = 0
    COORD_MAX = 1000

    def __init__(self, reader: Callable[[str], str] = input,
                 writer: Callable[..., None] = print) -> None:
        """Create an input manager.

        Args:
            reader: Function used to read a line (injectable for testing).
            writer: Function used to print messages.
        """
        self._reader = reader
        self._writer = writer
        self.history: List[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read one line from the user, stripped of surrounding whitespace."""
        return self._reader(prompt).strip()

    def resolve_command(self, line: str) -> Tuple[str, List[str]]:
        """Parse a command line, expanding shortcuts and history references.

        Supported history forms: ``!!`` repeats the last command, ``!N``
        repeats command number N from the ``history`` listing.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command_name, argument_tokens)``.

        Raises:
            ValueError: If the command is empty, unknown or refers to missing
                history.
        """
        text = line.strip()
        if text == "!!":
            if not self.history:
                raise ValueError("no command in history to repeat")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"no history entry {index}")
            text = self.history[index - 1]
        tokens = text.split()
        if not tokens:
            raise ValueError("empty command")
        key = tokens[0].lower()
        name = self.SHORTCUTS.get(key, key)
        if name not in self.COMMANDS:
            raise ValueError(f"unknown command '{tokens[0]}'; type 'help'")
        self.history.append(text)
        if len(self.history) > HISTORY_LIMIT:
            del self.history[0]
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(text: str) -> List[int]:
        """Parse four integer coordinates separated by spaces or commas.

        Args:
            text: Input text, e.g. ``"100 200 300 400"``.

        Returns:
            List of four integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        parts = [p for p in re.split(r"[\s,]+", text.strip()) if p]
        if len(parts) != 4:
            raise ValueError(f"expected 4 integers, got {len(parts)}")
        values: List[int] = []
        for part in parts:
            try:
                values.append(int(part))
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
        for value in values:
            if not InputManager.COORD_MIN <= value <= InputManager.COORD_MAX:
                raise ValueError(
                    f"{value} is outside the range "
                    f"{InputManager.COORD_MIN}-{InputManager.COORD_MAX}")
        return values

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Prompt until valid coordinates are entered or the user cancels.

        Returns:
            Four validated integers, or None if cancelled.
        """
        prompt = ("Enter restaurant x y and customer x y (0-1000), "
                  "or 'cancel': ")
        while True:
            text = self.read_line(prompt)
            if text.lower() in ("cancel", "c", ""):
                return None
            try:
                return self.parse_coordinates(text)
            except ValueError as exc:
                self._writer(f"Invalid input: {exc}. Please try again.")
