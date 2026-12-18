"""Command parsing, input validation and command history."""

import logging
from dataclasses import dataclass, field
from typing import List, Optional

from grid import MAP_SIZE

logger = logging.getLogger(__name__)

COORDINATE_LABELS = ("Restaurant x", "Restaurant y", "Customer x", "Customer y")

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "tick": "tick", "t": "tick",
    "map": "map", "m": "map",
    "history": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

MAX_HISTORY = 500


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


@dataclass
class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name (e.g. ``"start"``).
        arguments: Remaining whitespace-separated tokens.
    """

    name: str
    arguments: List[str] = field(default_factory=list)


class InputManager:
    """Reads, expands, parses and validates user commands.

    Attributes:
        command_history: Previously entered command lines (oldest first).
        prompt: Default prompt string.
    """

    def __init__(self, prompt: str = "dispatch> ") -> None:
        """Create the input manager and enable line editing if available.

        Args:
            prompt: Default prompt shown before each command.
        """
        self.prompt = prompt
        self.command_history: List[str] = []
        self._enable_readline()

    @staticmethod
    def _enable_readline() -> None:
        """Enable arrow-key history on platforms where readline exists."""
        try:
            import readline  # noqa: F401  pylint: disable=unused-import
        except ImportError:
            logger.debug("readline unavailable; line editing disabled")

    def read_line(self, prompt: Optional[str] = None) -> str:
        """Read one line from standard input with shortcut expansion.

        Args:
            prompt: Optional prompt overriding the default.

        Returns:
            The stripped (and possibly expanded) input line.

        Raises:
            InputError: If a history shortcut cannot be resolved.
        """
        raw = input(self.prompt if prompt is None else prompt).strip()
        line = self._expand_history(raw)
        if line:
            self._remember(line)
        return line

    def _expand_history(self, line: str) -> str:
        """Resolve ``!!`` and ``!n`` shortcuts."""
        if line == "!!":
            if not self.command_history:
                raise InputError("No previous command in history.")
            return self.command_history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                raise InputError(f"History item {index} does not exist.")
            return self.command_history[index - 1]
        return line

    def _remember(self, line: str) -> None:
        """Store a command line, keeping the history bounded."""
        self.command_history.append(line)
        overflow = len(self.command_history) - MAX_HISTORY
        if overflow > 0:
            del self.command_history[:overflow]

    def parse(self, line: str) -> Optional[Command]:
        """Parse a command line into a :class:`Command`.

        Args:
            line: Raw command text.

        Returns:
            The parsed command, or None for an empty line.
        """
        tokens = line.split()
        if not tokens:
            return None
        name = tokens[0].lower()
        name = COMMAND_ALIASES.get(name, name)
        return Command(name=name, arguments=tokens[1:])

    @staticmethod
    def parse_coordinates(args: List[str]) -> List[int]:
        """Validate four integer coordinates in range 0-800.

        Args:
            args: Tokens ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The four validated integers.

        Raises:
            InputError: If the count is wrong, a token is not an integer, or a
                value is outside 0-800.
        """
        if len(args) != 4:
            raise InputError(
                f"Expected 4 integers (restaurant x y, customer x y), got {len(args)}.")
        values: List[int] = []
        for label, token in zip(COORDINATE_LABELS, args):
            try:
                value = int(token)
            except ValueError as exc:
                raise InputError(f"{label} '{token}' is not an integer.") from exc
            if not 0 <= value <= MAP_SIZE:
                raise InputError(
                    f"{label} {value} is out of range; coordinates must be 0-{MAP_SIZE}.")
            values.append(value)
        return values
