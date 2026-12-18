"""Command parsing, coordinate validation and command history."""

from __future__ import annotations

import logging
from typing import Callable, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

MIN_COORD = 0
MAX_COORD = 800


class InputError(ValueError):
    """Raised for malformed or invalid user input."""


class InputManager:
    """Read and validate user commands."""

    SHORTCUTS = {
        "s": "start",
        "t": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "k": "tick",
        "w": "save",
        "h": "help",
        "q": "quit",
    }
    COMMANDS = (
        "start", "status", "orders", "riders", "map", "tick",
        "save", "history", "help", "quit", "exit",
    )

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        """Create the manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
        """
        self._input = input_func
        self.history: List[str] = []
        self._setup_readline()

    @staticmethod
    def _setup_readline() -> None:
        """Enable arrow-key editing and history when readline is available."""
        try:
            import readline  # noqa: F401  (imported for its side effects)
        except ImportError:
            logger.debug("readline not available; history editing disabled")

    def read_line(self, prompt: str) -> str:
        """Read a raw line. EOF propagates as EOFError."""
        return self._input(prompt)

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read a command line, supporting ``!!`` to repeat the last command.

        Returns:
            The normalised command line (empty string for blank input).
            ``quit`` is returned when input ends (EOF or Ctrl+C).
        """
        try:
            line = self._input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return "quit"
        if line == "!!":
            if not self.history:
                raise InputError("No previous command to repeat")
            line = self.history[-1]
        if line:
            self.history.append(line)
        return line

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a normalised command and its arguments.

        Raises:
            InputError: If the command is unknown.
        """
        parts = line.split()
        if not parts:
            return "", []
        cmd = parts[0].lower()
        args = parts[1:]
        if len(cmd) == 1 and cmd in self.SHORTCUTS:
            cmd = self.SHORTCUTS[cmd]
        if cmd == "exit":
            cmd = "quit"
        if cmd not in self.COMMANDS:
            raise InputError(f"Unknown command '{parts[0]}'. Type 'help' for a list.")
        return cmd, args

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Accepts whitespace- or comma-separated values.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        cleaned = " ".join(tokens).replace(",", " ").split()
        if len(cleaned) != 4:
            raise InputError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for token in cleaned:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not MIN_COORD <= value <= MAX_COORD:
                raise InputError(
                    f"Coordinate {value} is out of range {MIN_COORD}-{MAX_COORD}")
            values.append(value)
        return values

    def last_command(self) -> Optional[str]:
        """Return the most recent command, or None."""
        return self.history[-1] if self.history else None
