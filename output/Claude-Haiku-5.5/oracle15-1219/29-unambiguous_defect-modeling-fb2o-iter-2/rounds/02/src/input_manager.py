"""Command parsing, shortcut handling, history and input validation."""

from __future__ import annotations

from typing import Callable, List, Optional, Sequence, Tuple

import config

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

HISTORY_LIMIT = 200
COORD_PROMPT = (
    "Enter restaurant_x restaurant_y customer_x customer_y "
    "(0-800, 'cancel' to abort): "
)


class InputManager:
    """Reads and validates user commands."""

    def __init__(self, reader: Optional[Callable[[str], str]] = None) -> None:
        """Create the input manager.

        Args:
            reader: Function used to read one line (``input`` by default).
        """
        self.command_history: List[str] = []
        self._reader = reader or input

    def read_line(self, prompt: str) -> str:
        """Read one stripped line from the user.

        Raises:
            EOFError: If input is closed.
        """
        return self._reader(prompt).strip()

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read a command line, expanding ``!!`` and ``!n`` shortcuts.

        Args:
            prompt: Prompt shown to the user.

        Returns:
            The command text to execute (may be empty).

        Raises:
            ValueError: If a history shortcut refers to a missing command.
        """
        line = self.read_line(prompt)
        if line == "!!":
            if not self.command_history:
                raise ValueError("no previous command to repeat")
            line = self.command_history[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:]) - 1
            if not 0 <= index < len(self.command_history):
                raise ValueError(f"no history entry {line[1:]}")
            line = self.command_history[index]
        if line:
            self._remember(line)
        return line

    def _remember(self, line: str) -> None:
        """Append ``line`` to the history, keeping it bounded."""
        self.command_history.append(line)
        if len(self.command_history) > HISTORY_LIMIT:
            del self.command_history[: len(self.command_history) - HISTORY_LIMIT]

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a normalised name and arguments.

        Args:
            line: Raw command text.

        Returns:
            ``(command_name, arguments)``. The name is lower case and aliases
            are expanded.
        """
        parts = line.split()
        if not parts:
            return "", []
        name = parts[0].lower()
        return ALIASES.get(name, name), parts[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Exactly four strings: restaurant x, y and customer x, y.

        Returns:
            The four integers.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(f"expected 4 coordinates, got {len(tokens)}")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= config.MAP_SIZE:
                raise ValueError(
                    f"coordinate {value} is outside the range 0-{config.MAP_SIZE}"
                )
            values.append(value)
        return values

    def read_coordinates(self) -> Optional[List[int]]:
        """Prompt until four valid coordinates are entered.

        Returns:
            The four coordinates, or None if the user cancels.

        Raises:
            EOFError: If input is closed.
        """
        while True:
            line = self.read_line(COORD_PROMPT)
            if line.lower() in ("", "cancel", "c"):
                return None
            try:
                return self.parse_coordinates(line.split())
            except ValueError as exc:
                print(f"Invalid input: {exc}. Please try again.")
