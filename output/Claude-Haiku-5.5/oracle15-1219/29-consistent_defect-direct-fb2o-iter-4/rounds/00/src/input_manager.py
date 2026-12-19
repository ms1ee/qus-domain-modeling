"""Command parsing, input validation, shortcuts and command history."""

import logging
from typing import Callable, List, Sequence, Tuple

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

logger = logging.getLogger("dispatch.input")

MAX_COORDINATE = 1000
MAX_HISTORY = 100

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
    "run": "run",
    "history": "history",
    "help": "help",
    "h": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}

COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


class InputError(ValueError):
    """Raised for malformed or invalid user input."""


class InputManager:
    """Reads, validates and parses user commands."""

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create an input manager.

        Args:
            reader: Callable used to read a line (``input`` by default; may
                be replaced in tests or scripts).
        """
        self._reader = reader
        self.history: List[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one command line, resolving ``!!`` and ``!n`` shortcuts.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The normalised command line (may be empty).

        Raises:
            EOFError: If input is closed.
            InputError: If a history shortcut cannot be resolved.
        """
        raw = self._reader(prompt).strip()
        if raw == "!!":
            if not self.history:
                raise InputError("No previous command in history.")
            raw = self.history[-1]
        elif raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"No history entry #{index}.")
            raw = self.history[index - 1]
        if raw:
            self._remember(raw)
        return raw

    def _remember(self, line: str) -> None:
        """Append a command to history, keeping at most ``MAX_HISTORY`` entries."""
        self.history.append(line)
        if len(self.history) > MAX_HISTORY:
            del self.history[0]

    def history_lines(self) -> List[str]:
        """Return the history as numbered display lines."""
        if not self.history:
            return ["No command history yet."]
        return [f"{i:>3}  {cmd}" for i, cmd in enumerate(self.history, start=1)]

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            ``(command_name, args)``. The name is ``""`` for blank input.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        name = COMMAND_ALIASES.get(word)
        if name is None:
            raise InputError(f"Unknown command '{word}'. Type 'help' for the command list.")
        return name, tokens[1:]

    @staticmethod
    def parse_coordinate_value(token: object, label: str = "value") -> int:
        """Parse and validate one coordinate.

        Args:
            token: Raw token (string or int).
            label: Name used in error messages.

        Returns:
            The integer value.

        Raises:
            InputError: If the value is not an integer or out of range.
        """
        try:
            value = int(str(token).strip())
        except ValueError:
            raise InputError(f"{label} '{token}' is not an integer.") from None
        if not 0 <= value <= MAX_COORDINATE:
            raise InputError(f"{label} {value} is out of range 0-{MAX_COORDINATE}.")
        return value

    @classmethod
    def parse_coordinates(cls, tokens: Sequence[object]) -> List[int]:
        """Parse and validate four coordinates.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The four validated integers.

        Raises:
            InputError: If the count or any value is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                f"Expected 4 coordinates (restaurant x y, customer x y); got {len(tokens)}."
            )
        return [
            cls.parse_coordinate_value(token, COORDINATE_LABELS[index].capitalize())
            for index, token in enumerate(tokens)
        ]

    def prompt_coordinates(self) -> List[int]:
        """Interactively prompt for the four order coordinates.

        Returns:
            The four validated integers.

        Raises:
            InputError: If any entered value is invalid.
        """
        values: List[int] = []
        for label in COORDINATE_LABELS:
            raw = self._reader(f"  {label} (0-{MAX_COORDINATE}): ").strip()
            values.append(self.parse_coordinate_value(raw, label.capitalize()))
        return values

    @staticmethod
    def parse_positive_int(tokens: Sequence[str], default: int, maximum: int) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens (may be empty).
            default: Value used when no argument is supplied.
            maximum: Largest accepted value.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the argument is not a positive integer within range.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer.") from None
        if not 1 <= value <= maximum:
            raise InputError(f"Count must be between 1 and {maximum}.")
        return value
