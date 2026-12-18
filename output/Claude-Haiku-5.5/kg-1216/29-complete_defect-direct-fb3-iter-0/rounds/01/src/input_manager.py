"""Command parsing, input validation, shortcuts and command history."""

from __future__ import annotations

import logging
from typing import Any, Callable

from order_model import MAP_SIZE

try:  # enables line editing and arrow-key history where available
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - not available on some platforms
    readline = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

COMMANDS = ("start", "status", "orders", "riders", "map", "tick", "history", "help", "quit", "exit")
ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "history",
    "?": "help",
    "q": "quit",
    "x": "exit",
}
COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")
MAX_HISTORY = 200


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads, validates and records user commands."""

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create an input manager.

        Args:
            reader: Function used to read one line (defaults to ``input``).
        """
        self._reader = reader
        self.history: list[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line from the user.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped line. End-of-file is reported as the 'exit' command.
        """
        try:
            line = self._reader(prompt)
        except EOFError:
            return "exit"
        return line.strip()

    def record(self, line: str) -> None:
        """Store a successfully read command in the history.

        Args:
            line: Raw command text.
        """
        if not line:
            return
        self.history.append(line)
        if len(self.history) > MAX_HISTORY:
            del self.history[0]
        if readline is not None:
            try:
                readline.add_history(line)
            except Exception:  # pragma: no cover - platform specific
                logger.debug("readline history unavailable")

    @staticmethod
    def parse_command(line: str) -> tuple[str, list[str]]:
        """Split a command line into the command name and its arguments.

        Args:
            line: Raw command text.

        Returns:
            Tuple of (canonical command name, argument tokens).

        Raises:
            InputError: If the command is empty or unknown.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("empty command; type 'help' for a list of commands")
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        if name not in COMMANDS:
            raise InputError(f"unknown command '{tokens[0]}'; type 'help' for a list of commands")
        return name, tokens[1:]

    @staticmethod
    def parse_int(token: Any, label: str) -> int:
        """Convert a token to an integer coordinate in the range 0-800.

        Args:
            token: Raw token.
            label: Name of the value, used in error messages.

        Returns:
            The integer value.

        Raises:
            InputError: If the token is not an integer or is out of range.
        """
        try:
            value = int(str(token).strip())
        except ValueError:
            raise InputError(f"{label} must be an integer, got '{token}'") from None
        if not 0 <= value <= MAP_SIZE:
            raise InputError(f"{label} {value} is out of range 0-{MAP_SIZE}")
        return value

    def parse_coordinates(self, tokens: list[str]) -> list[int]:
        """Parse four coordinates supplied on the command line.

        Accepts space- or comma-separated values.

        Args:
            tokens: Argument tokens after the command name.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: If the count or values are invalid.
        """
        parts = " ".join(tokens).replace(",", " ").split()
        if len(parts) != 4:
            raise InputError(
                f"expected 4 integers (restaurant x y, customer x y), got {len(parts)}"
            )
        return [self.parse_int(part, label) for part, label in zip(parts, COORDINATE_LABELS)]

    def prompt_coordinates(self) -> list[int]:
        """Ask the user for the four coordinates one by one.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: If any value is invalid.
        """
        values = []
        for label in COORDINATE_LABELS:
            raw = self.read_line(f"  {label} (0-{MAP_SIZE}): ")
            values.append(self.parse_int(raw, label))
        return values
