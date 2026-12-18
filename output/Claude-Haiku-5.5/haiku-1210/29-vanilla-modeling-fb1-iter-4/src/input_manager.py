"""Command parsing, shortcut resolution, history and input validation."""

import re
from typing import Callable, List, Optional, Tuple

GRID_LIMIT = 800


class InputManager:
    """Reads and validates user commands.

    Shortcut keys (e.g. ``s`` for ``status``), ``!!`` (repeat last command)
    and ``!n`` (repeat command number n) are supported. Every accepted command
    is stored in ``command_history``.
    """

    SHORTCUTS = {
        "s": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "h": "help",
        "?": "help",
        "c": "check",
        "q": "quit",
        "x": "exit",
    }

    def __init__(self, reader: Optional[Callable[[str], str]] = None) -> None:
        """Create the input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
                Injectable for testing.
        """
        self._reader = reader or input
        self.command_history: List[str] = []

    def read_line(self, prompt: str = "> ") -> Optional[str]:
        """Read one raw line.

        Returns:
            The line, or None on end of input.
        """
        try:
            return self._reader(prompt)
        except EOFError:
            return None

    def read_command(self, prompt: str = "dispatch> ") -> Optional[str]:
        """Read a command line, resolving history references.

        Returns:
            The command text (possibly empty), or None on end of input.

        Raises:
            ValueError: If a history reference is invalid.
        """
        raw = self.read_line(prompt)
        if raw is None:
            return None
        line = raw.strip()
        if line == "!!":
            if not self.command_history:
                raise ValueError("no command in history to repeat")
            line = self.command_history[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                raise ValueError(f"history entry {index} does not exist")
            line = self.command_history[index - 1]
        if line:
            self.command_history.append(line)
        return line

    @staticmethod
    def split_tokens(text: str) -> List[str]:
        """Split text on whitespace and commas."""
        return [t for t in re.split(r"[\s,]+", text.strip()) if t]

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command text.

        Returns:
            ``(command, args)``; command is "" for an empty line.
        """
        tokens = self.split_tokens(line)
        if not tokens:
            return "", []
        command = tokens[0].lower()
        command = self.SHORTCUTS.get(command, command)
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The four coordinates as ints.

        Raises:
            ValueError: On wrong count, non-integer input, or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integer coordinates "
                f"(restaurant_x restaurant_y customer_x customer_y), got {len(tokens)}"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= GRID_LIMIT:
                raise ValueError(
                    f"coordinate {value} is outside the range 0-{GRID_LIMIT}"
                )
            values.append(value)
        return values
