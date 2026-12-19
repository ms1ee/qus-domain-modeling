"""Command parsing, input validation and command history."""

from __future__ import annotations

from typing import List, Tuple

from config import MAP_SIZE

COMMANDS = {
    "start",
    "status",
    "orders",
    "riders",
    "map",
    "tick",
    "history",
    "save",
    "help",
    "quit",
    "exit",
}

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

_FIELD_NAMES = ["restaurant x", "restaurant y", "customer x", "customer y"]


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Parses user commands, validates coordinates and keeps history."""

    def __init__(self, history_limit: int = 200) -> None:
        """Create the input manager and enable line editing when available.

        Args:
            history_limit: Maximum number of commands kept in history.
        """
        self.history: List[str] = []
        self.history_limit = history_limit
        try:  # readline gives arrow-key history on supporting platforms
            import readline  # noqa: F401  pylint: disable=unused-import
        except ImportError:
            pass

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line from standard input.

        Returns:
            The entered text; ``"quit"`` on end-of-file.
        """
        try:
            return input(prompt)
        except EOFError:
            return "quit"

    def expand_history(self, line: str) -> str:
        """Resolve ``!!`` and ``!n`` history references.

        Args:
            line: Raw user input.

        Returns:
            The expanded command text.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        text = line.strip()
        if text == "!!":
            if not self.history:
                raise InputError("no previous command in history")
            return self.history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"history item {index} does not exist")
            return self.history[index - 1]
        return line

    def record(self, line: str) -> None:
        """Append a non-empty command to the history."""
        if not line.strip():
            return
        self.history.append(line.strip())
        if len(self.history) > self.history_limit:
            del self.history[0]

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and its arguments.

        Args:
            line: Command text.

        Returns:
            Tuple of (command name, argument tokens). Command is empty for
            blank input.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        head = tokens[0].lower()
        command = SHORTCUTS.get(head, head)
        if command not in COMMANDS:
            raise InputError(f"unknown command '{tokens[0]}'. Type 'help' for the list.")
        return command, tokens[1:]

    @staticmethod
    def parse_int(token: str, name: str) -> int:
        """Parse an integer token with a readable error message.

        Args:
            token: Text to parse.
            name: Field name used in error messages.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the token is not an integer.
        """
        try:
            return int(token)
        except (TypeError, ValueError):
            raise InputError(f"{name} must be an integer, got '{token}'") from None

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate the four order coordinates.

        Commas are accepted as separators, e.g. ``100,200 300,400``.

        Args:
            tokens: Coordinate tokens entered by the user.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: If the count, type or range is invalid.
        """
        text = " ".join(tokens).replace(",", " ")
        parts = text.split()
        if len(parts) != 4:
            raise InputError(
                f"expected 4 integers (restaurant x y, customer x y), got {len(parts)}"
            )
        values: List[int] = []
        for token, name in zip(parts, _FIELD_NAMES):
            value = self.parse_int(token, name)
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"{name} must be between 0 and {MAP_SIZE}, got {value}")
            values.append(value)
        return values

    @staticmethod
    def parse_optional_count(tokens: List[str], default: int, maximum: int) -> int:
        """Parse an optional positive count argument.

        Args:
            tokens: Argument tokens (only the first is used).
            default: Value when no argument is given.
            maximum: Upper bound for the count.

        Returns:
            The validated count.

        Raises:
            InputError: If the value is not a positive integer within bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"count must be an integer, got '{tokens[0]}'") from None
        if not 1 <= value <= maximum:
            raise InputError(f"count must be between 1 and {maximum}")
        return value
