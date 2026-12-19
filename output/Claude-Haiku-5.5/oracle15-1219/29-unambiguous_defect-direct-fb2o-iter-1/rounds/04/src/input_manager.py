"""Command parsing, input validation and command history."""

import logging
from typing import Callable, List, Optional, Tuple

try:  # Line editing and arrow-key history where the platform supports it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - e.g. Windows without pyreadline
    readline = None

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 800
TICK_MAX = 1000
COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")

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
    "save": "save",
    "history": "history",
    "hist": "history",
    "help": "help",
    "h": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads, parses and validates user commands."""

    def __init__(self, reader: Callable[[str], str] = input, max_history: int = 200) -> None:
        """Create the input manager.

        Args:
            reader: Callable used to read a line (``input`` by default).
            max_history: Maximum number of remembered commands.
        """
        self._reader = reader
        self._history: List[str] = []
        self._max_history = max_history

    @property
    def history(self) -> List[str]:
        """Return a copy of the command history."""
        return list(self._history)

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read one command line, expanding ``!n`` history recalls.

        Raises:
            EOFError: At end of input.
            InputError: If a history recall is invalid.
        """
        raw = self._reader(prompt).strip()
        if raw.startswith("!"):
            token = raw[1:]
            if not token.isdigit():
                raise InputError("History recall uses '!<number>', for example '!2'.")
            index = int(token)
            if not 1 <= index <= len(self._history):
                raise InputError(f"No history entry {index}.")
            raw = self._history[index - 1]
            print(f"Re-running: {raw}")
        if raw:
            self._history.append(raw)
            if len(self._history) > self._max_history:
                del self._history[0]
        return raw

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and arguments.

        Returns:
            ``(command, args)``; command is ``""`` for blank input and
            ``"unknown"`` for unrecognised words.
        """
        parts = line.split()
        if not parts:
            return "", []
        return COMMAND_ALIASES.get(parts[0].lower(), "unknown"), parts[1:]

    @staticmethod
    def parse_int(token: str, name: str) -> int:
        """Parse an integer token, raising InputError with a clear message."""
        try:
            return int(token)
        except (TypeError, ValueError):
            raise InputError(f"{name} must be an integer, got '{token}'.") from None

    @staticmethod
    def validate_coordinate(value: int, name: str) -> int:
        """Check that a coordinate lies within the 0-800 map range."""
        if not COORD_MIN <= value <= COORD_MAX:
            raise InputError(f"{name} must be between {COORD_MIN} and {COORD_MAX}, got {value}.")
        return value

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Parse and validate four coordinates.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            List of four validated integers.
        """
        if len(tokens) != 4:
            raise InputError(
                "start needs four integers: restaurant_x restaurant_y customer_x customer_y."
            )
        values = []
        for token, label in zip(tokens, COORD_LABELS):
            value = self.parse_int(token, label)
            values.append(self.validate_coordinate(value, label))
        return values

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for the four coordinates.

        Returns:
            List of four validated integers, or None if the user cancelled
            by entering a blank line.
        """
        print("Enter coordinates from 0 to 800 (leave blank to cancel).")
        values: List[int] = []
        for label in COORD_LABELS:
            while True:
                raw = self._reader(f"{label}: ").strip()
                if raw == "":
                    return None
                try:
                    value = self.parse_int(raw, label)
                    values.append(self.validate_coordinate(value, label))
                    break
                except InputError as exc:
                    print(f"  {exc}")
        return values

    def parse_tick_count(self, args: List[str]) -> int:
        """Parse the optional tick count argument of the ``tick`` command."""
        if not args:
            return 1
        if len(args) > 1:
            raise InputError("tick takes at most one argument: the number of ticks.")
        count = self.parse_int(args[0], "tick count")
        if not 1 <= count <= TICK_MAX:
            raise InputError(f"tick count must be between 1 and {TICK_MAX}.")
        return count
