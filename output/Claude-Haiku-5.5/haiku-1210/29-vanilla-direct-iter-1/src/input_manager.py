"""Command parsing, input validation and command history."""

from __future__ import annotations

import logging
from typing import Callable, List, Sequence, Tuple

from path_planner import MAP_SIZE

logger = logging.getLogger("dispatch.input")

PROMPT = "dispatch> "
MAX_COORD_ATTEMPTS = 3

COMMAND_ALIASES = {
    "start": "start",
    "s": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "check": "check",
    "c": "check",
    "save": "save",
    "sv": "save",
    "history": "history",
    "hist": "history",
    "help": "help",
    "h": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}


class InputManager:
    """Reads, parses and validates user commands.

    Shortcut keys (for example ``s`` for ``start``) and the ``!!`` repeat
    shortcut are supported. Command history is kept in memory and, when the
    platform provides it, line editing is enabled through ``readline``.
    """

    def __init__(
        self,
        reader: Callable[[str], str] = input,
        writer: Callable[[str], None] = print,
    ) -> None:
        """Create the input manager.

        Args:
            reader: Function used to read a line (default ``input``).
            writer: Function used to print messages (default ``print``).
        """
        self._reader = reader
        self._writer = writer
        self._history: List[str] = []
        self._enable_line_editing()

    @property
    def history(self) -> List[str]:
        """A copy of the command history."""
        return list(self._history)

    @staticmethod
    def _enable_line_editing() -> None:
        """Enable arrow-key history editing when readline is available."""
        try:
            import readline  # noqa: F401  (imported for side effects)
        except ImportError:
            logger.debug("readline not available; line editing disabled")

    def read_line(self, prompt: str) -> str:
        """Read one stripped line of user input."""
        return self._reader(prompt).strip()

    def read_command(self) -> Tuple[str, List[str]]:
        """Read and parse the next command.

        Returns:
            Tuple of (command name, argument tokens). Unknown commands return
            ``("unknown", [word])``. Empty input returns ``("", [])``.
        """
        raw = self.read_line(PROMPT)
        if raw == "!!":
            if not self._history:
                self._writer("No previous command to repeat.")
                return ("", [])
            raw = self._history[-1]
            self._writer(f"Repeating: {raw}")
        elif raw:
            self._history.append(raw)
        return self.parse_command(raw)

    def parse_command(self, raw: str) -> Tuple[str, List[str]]:
        """Split a raw line into a canonical command and its arguments."""
        parts = raw.split()
        if not parts:
            return ("", [])
        word = parts[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            return ("unknown", [word])
        return (command, parts[1:])

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Commas or spaces may separate the values.

        Args:
            tokens: Argument tokens after the ``start`` command.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        text = " ".join(tokens).replace(",", " ")
        parts = text.split()
        if len(parts) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values: List[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"{value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def request_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Return validated coordinates from arguments or an interactive prompt.

        Args:
            tokens: Inline arguments given with ``start``; may be empty.

        Returns:
            Four validated integers.

        Raises:
            ValueError: If the user fails validation too many times.
        """
        if tokens:
            return self.parse_coordinates(tokens)
        for _ in range(MAX_COORD_ATTEMPTS):
            text = self.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y (0-800): "
            )
            try:
                return self.parse_coordinates(text.split())
            except ValueError as exc:
                self._writer(f"Invalid input: {exc}")
        raise ValueError("too many invalid attempts; order cancelled")

    def show_history(self) -> str:
        """Return the command history as numbered text."""
        if not self._history:
            return "Command history is empty."
        return "\n".join(f"{i:>3}  {cmd}" for i, cmd in enumerate(self._history, 1))
