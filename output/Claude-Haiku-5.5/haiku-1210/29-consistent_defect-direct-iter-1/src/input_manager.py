"""Command parsing, shortcut resolution, history, and input validation."""

import logging
from typing import Callable, List, Optional, Sequence, Tuple

logger = logging.getLogger("dispatch.input")

COORD_MIN = 0
COORD_MAX = 1000
COORD_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]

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
    "w": "save",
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
    """Raised when user input cannot be parsed or validated."""


class InputManager:
    """Parses user commands and validates coordinate input."""

    def __init__(self, max_history: int = 100) -> None:
        """Create the input manager.

        Args:
            max_history: Maximum number of commands kept in history.
        """
        self.history: List[str] = []
        self.max_history = max_history
        try:
            import readline  # noqa: F401  (enables arrow-key history on Unix)
        except ImportError:
            logger.debug("readline not available; command history is still recorded")

    def expand(self, line: str) -> str:
        """Resolve history shortcuts ``!!`` and ``!n`` to a concrete command.

        Args:
            line: Raw user input.

        Returns:
            The stripped command text to execute.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.history:
                raise InputError("no previous command in history")
            return self.history[-1]
        if stripped.startswith("!") and stripped[1:].isdigit():
            index = int(stripped[1:]) - 1
            if not 0 <= index < len(self.history):
                raise InputError(f"no history entry {stripped[1:]}")
            return self.history[index]
        return stripped

    def record(self, line: str) -> None:
        """Add a command to the history, skipping immediate duplicates.

        Args:
            line: Executed command text.
        """
        if not line.strip():
            return
        if self.history and self.history[-1] == line:
            return
        self.history.append(line)
        if len(self.history) > self.max_history:
            del self.history[0]

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Command text.

        Returns:
            Tuple of (canonical command or ``""`` for empty input, arguments).

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        command = COMMAND_ALIASES.get(tokens[0].lower())
        if command is None:
            raise InputError(f"unknown command '{tokens[0]}'. Type 'help' for a list of commands.")
        return command, tokens[1:]

    @staticmethod
    def parse_int(text: str, label: str) -> int:
        """Parse an integer value.

        Args:
            text: Text to parse.
            label: Human-readable name used in error messages.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the text is not an integer.
        """
        try:
            return int(text)
        except (TypeError, ValueError):
            raise InputError(f"{label} must be an integer, got '{text}'.") from None

    @staticmethod
    def _check_range(label: str, value: int) -> None:
        """Ensure a coordinate lies within the accepted input range.

        Args:
            label: Name of the coordinate for error messages.
            value: Coordinate value.

        Raises:
            InputError: If the value is outside 0-1000.
        """
        if not COORD_MIN <= value <= COORD_MAX:
            raise InputError(f"{label} must be between {COORD_MIN} and {COORD_MAX}, got {value}.")

    def validate_coordinates(self, values: Sequence[int]) -> List[int]:
        """Validate four coordinates against the input range.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The validated list of integers.

        Raises:
            InputError: If any value is out of range.
        """
        for label, value in zip(COORD_LABELS, values):
            self._check_range(label, value)
        return list(values)

    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Parse and validate four coordinate tokens.

        Args:
            tokens: Four textual integers.

        Returns:
            The validated coordinates.

        Raises:
            InputError: If the count is wrong, a token is not an integer, or a
                value is out of range.
        """
        if len(tokens) != 4:
            raise InputError(
                "start expects 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = [self.parse_int(token, label) for token, label in zip(tokens, COORD_LABELS)]
        return self.validate_coordinates(values)

    def prompt_coordinates(
        self,
        input_func: Callable[[str], str],
        output: Callable[[str], None],
    ) -> Optional[List[int]]:
        """Interactively ask for the four coordinates, re-prompting on errors.

        Args:
            input_func: Function used to read a line (e.g. ``input``).
            output: Function used to print messages.

        Returns:
            Validated coordinates, or ``None`` when cancelled or input ends.
        """
        values: List[int] = []
        for label in COORD_LABELS:
            while True:
                try:
                    raw = input_func(f"  {label} (0-1000, 'cancel' to abort): ")
                except (EOFError, KeyboardInterrupt):
                    return None
                text = raw.strip()
                if text.lower() == "cancel":
                    return None
                try:
                    value = self.parse_int(text, label)
                    self._check_range(label, value)
                except InputError as exc:
                    output(f"  Invalid input: {exc}")
                    continue
                values.append(value)
                break
        return values
