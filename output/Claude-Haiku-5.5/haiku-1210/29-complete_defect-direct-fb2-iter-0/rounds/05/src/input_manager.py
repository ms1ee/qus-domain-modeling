"""Command parsing, shortcut resolution, input validation and history."""

from typing import Callable, List, Sequence, Tuple

from config import CONFIG

COMMANDS = (
    "start",
    "status",
    "orders",
    "riders",
    "map",
    "tick",
    "save",
    "history",
    "help",
    "quit",
    "exit",
)

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "hi": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads and validates user commands."""

    MAX_HISTORY = 200

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create the manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader
        self._history: List[str] = []

    @property
    def history(self) -> List[str]:
        """Copy of the command history."""
        return list(self._history)

    def read_line(self, prompt: str) -> str:
        """Read one stripped line, supporting '!!' to repeat the last command.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The entered line (may be empty).

        Raises:
            InputError: If '!!' is used with empty history.
            EOFError: At end of input.
        """
        line = self._reader(prompt).strip()
        if line == "!!":
            if not self._history:
                raise InputError("no previous command to repeat")
            line = self._history[-1]
            print(f"Repeating: {line}")
        if line:
            self._history.append(line)
            if len(self._history) > self.MAX_HISTORY:
                del self._history[: len(self._history) - self.MAX_HISTORY]
        return line

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a line into a canonical command name and its arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command, args)``; command is "" for blank input.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        command = SHORTCUTS.get(name, name)
        if command not in COMMANDS:
            raise InputError(f"unknown command '{tokens[0]}'")
        return command, tokens[1:]

    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Parse four integer coordinates in the range 0-map_size.

        Accepts forms such as ``1 2 3 4``, ``1,2,3,4`` or ``[1, 2, 3, 4]``.

        Args:
            tokens: Tokens making up the coordinates.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: If the format or values are invalid.
        """
        text = " ".join(tokens)
        for ch in "[],":
            text = text.replace(ch, " ")
        parts = text.split()
        if len(parts) != 4:
            raise InputError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        limit = int(CONFIG["map_size"])
        values: List[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise InputError(f"'{part}' is not an integer") from None
            if not 0 <= value <= limit:
                raise InputError(f"coordinate {value} is out of range 0-{limit}")
            values.append(value)
        return values

    def parse_count(self, tokens: Sequence[str], default: int = 1) -> int:
        """Parse an optional positive tick count (1-1000).

        Args:
            tokens: Argument tokens after the command.
            default: Value used when no argument is given.

        Returns:
            The parsed count.

        Raises:
            InputError: If the value is not an integer in range.
        """
        if not tokens:
            return default
        try:
            count = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= count <= 1000:
            raise InputError("tick count must be between 1 and 1000")
        return count
