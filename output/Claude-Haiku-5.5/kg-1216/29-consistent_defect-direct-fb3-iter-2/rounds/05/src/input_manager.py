"""Command parsing, shortcut handling, history and input validation."""

from typing import List, Sequence, Tuple

from order_model import validate_coordinates


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
            "history", "help", "quit", "exit")

COMMAND_ALIASES = {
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
}


class InputManager:
    """Parses command lines and keeps a command history."""

    MAX_HISTORY = 200

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.history: List[str] = []

    def read_line(self, prompt: str, reader=input) -> str:
        """Read one line from the user and strip surrounding whitespace.

        Args:
            prompt: Prompt text shown to the user.
            reader: Callable used to read input (injectable for tests).

        Returns:
            The stripped input line.
        """
        return reader(prompt).strip()

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Parse a command line into a command name and arguments.

        Supports the '!!' (repeat last) and '!n' (repeat history item n)
        shortcuts. Successfully parsed commands are added to the history.

        Args:
            line: Raw command line.

        Returns:
            Tuple ``(command_name, arguments)``.

        Raises:
            InputError: If the command is empty, unknown or refers to a
                missing history entry.
        """
        text = line.strip()
        if not text:
            raise InputError("empty command")
        if text == "!!":
            if not self.history:
                raise InputError("no command in history")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"no history entry {index}")
            text = self.history[index - 1]

        tokens = text.split()
        raw_name = tokens[0].lower()
        name = COMMAND_ALIASES.get(raw_name, raw_name)
        if name not in COMMANDS:
            raise InputError(f"unknown command '{tokens[0]}'; type 'help'")
        self._remember(text)
        return name, tokens[1:]

    def _remember(self, text: str) -> None:
        """Append a command to history, trimming old entries."""
        self.history.append(text)
        if len(self.history) > self.MAX_HISTORY:
            del self.history[0]

    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates typed by the user.

        Args:
            tokens: Text tokens expected to hold restaurant and customer
                coordinates.

        Returns:
            List of four integers.

        Raises:
            InputError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
        try:
            return validate_coordinates(values)
        except ValueError as exc:
            raise InputError(str(exc)) from None

    def parse_count(self, tokens: Sequence[str], default: int,
                    maximum: int) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Command arguments.
            default: Value used when no argument is given.
            maximum: Largest accepted value.

        Returns:
            The parsed count.

        Raises:
            InputError: If the argument is not a positive integer within
                the allowed range.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= value <= maximum:
            raise InputError(f"count must be between 1 and {maximum}")
        return value
