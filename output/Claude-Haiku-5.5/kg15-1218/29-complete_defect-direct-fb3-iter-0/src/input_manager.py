"""Command parsing, input validation and command history."""

from __future__ import annotations

import logging
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from path_planner import MAP_SIZE

try:  # Enables arrow-key editing and history on platforms that support it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES: Dict[str, str] = {
    "start": "start", "a": "start", "1": "start",
    "status": "status", "st": "status", "2": "status",
    "orders": "orders", "o": "orders", "3": "orders",
    "riders": "riders", "r": "riders", "4": "riders",
    "map": "map", "m": "map", "5": "map",
    "save": "save", "6": "save",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputError(ValueError):
    """Raised when user input does not satisfy the command format rules."""


class InputManager:
    """Reads lines from the user, parses commands and validates coordinates."""

    def __init__(self, reader: Callable[[str], str] = input,
                 max_history: int = 100) -> None:
        """Create the input manager.

        Args:
            reader: Function used to read a line (``input`` by default).
            max_history: Number of commands kept in ``history``.
        """
        self._reader = reader
        self._max_history = max_history
        self.history: List[str] = []

    def read_line(self, prompt: str) -> Optional[str]:
        """Read one line of input.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped line, or None on end of input.
        """
        try:
            line = self._reader(prompt).strip()
        except EOFError:
            return None
        if line:
            self._remember(line)
        return line

    def read_command(self, prompt: str = "dispatch> ") -> Optional[str]:
        """Read a command line from the user.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped command, or None at end of input.
        """
        return self.read_line(prompt)

    def parse_command(self, line: str) -> Tuple[Optional[str], List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple ``(command, arguments)``; command is None when unknown.
        """
        parts = line.split()
        if not parts:
            return None, []
        return COMMAND_ALIASES.get(parts[0].lower()), parts[1:]

    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates ``rx ry cx cy`` in 0-800.

        Args:
            tokens: Text tokens to convert.

        Returns:
            List of four integers.

        Raises:
            InputError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise InputError(
                    f"coordinate {value} is outside the range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Ask the user for coordinates until they are valid or cancelled.

        Returns:
            Four validated integers, or None when cancelled or input ends.
        """
        prompt = ("Enter restaurant x y and customer x y "
                  "(0-800, blank to cancel): ")
        while True:
            line = self.read_line(prompt)
            if line is None or not line:
                return None
            try:
                return self.parse_coordinates(line.split())
            except InputError as exc:
                print(f"Invalid input: {exc}. Please try again.")

    def _remember(self, line: str) -> None:
        """Store a command in the history and in readline if available."""
        self.history.append(line)
        if len(self.history) > self._max_history:
            del self.history[0]
        if readline is not None:
            try:
                readline.add_history(line)
            except Exception:  # pragma: no cover - readline quirks
                logger.debug("readline history unavailable")
