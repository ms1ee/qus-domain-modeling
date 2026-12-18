"""Command-line input parsing, validation and command history."""

from __future__ import annotations

from typing import Callable, Sequence

from grid_map import MAP_SIZE

try:  # enables arrow-key history on platforms that provide readline
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None  # type: ignore[assignment]

COMMANDS = {"start", "status", "orders", "riders", "map", "tick",
            "history", "help", "quit", "exit"}
SHORTCUTS = {"n": "start", "s": "status", "o": "orders", "r": "riders",
             "m": "map", "t": "tick", "h": "help", "?": "help",
             "q": "quit", "x": "exit"}
MAX_HISTORY = 500


class InputError(ValueError):
    """Raised for malformed or out-of-range user input."""


class InputManager:
    """Reads, normalises, validates and records user commands."""

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create the input manager.

        Args:
            reader: Callable used to read a line (injectable for testing).
        """
        self.command_history: list[str] = []
        self._reader = reader

    def read_line(self, prompt: str) -> str:
        """Read one line; end-of-input is treated as ``quit``."""
        try:
            return self._reader(prompt)
        except EOFError:
            return "quit"

    def expand(self, line: str) -> str:
        """Expand the ``!!`` shortcut into the previous command."""
        if line.strip() == "!!":
            return self.command_history[-1] if self.command_history else ""
        return line

    def record(self, line: str) -> None:
        """Append a non-empty command to the history (bounded)."""
        if not line.strip():
            return
        self.command_history.append(line.strip())
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[:-MAX_HISTORY]

    def parse_command(self, line: str) -> tuple[str, list[str]]:
        """Split a line into a canonical command name and its arguments.

        Raises:
            InputError: If the command is unknown.
        """
        parts = line.strip().split()
        if not parts:
            return "", []
        word = parts[0].lower()
        command = SHORTCUTS.get(word, word)
        if command not in COMMANDS:
            raise InputError(f"Unknown command '{parts[0]}'. "
                             "Type 'help' for the command list.")
        return command, parts[1:]

    def parse_coordinates(self, tokens: Sequence[str]) -> list[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Words such as ``["100", "200", "300", "400"]``. Commas are
                accepted as separators.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        text = " ".join(tokens).replace(",", " ")
        parts = text.split()
        if len(parts) != 4:
            raise InputError("Expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y (each 0-800).")
        values: list[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError as exc:
                raise InputError(f"'{part}' is not an integer.") from exc
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"Coordinate {value} is out of range "
                                 f"0-{MAP_SIZE}.")
            values.append(value)
        return values

    def parse_positive_int(self, tokens: Sequence[str], default: int,
                           maximum: int) -> int:
        """Parse an optional positive integer argument.

        Raises:
            InputError: If the value is not an integer within 1..maximum.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError as exc:
            raise InputError(f"'{tokens[0]}' is not an integer.") from exc
        if not 1 <= value <= maximum:
            raise InputError(f"Value must be between 1 and {maximum}.")
        return value
