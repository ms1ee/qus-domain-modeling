"""Command parsing, shortcut and history handling, and input validation."""

import logging
from typing import Callable, List, Optional, Sequence, Tuple

import config
import order_model

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COMMANDS: Tuple[str, ...] = (
    "start", "status", "orders", "riders", "tick", "map", "history", "help", "quit", "exit",
)
ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "t": "tick",
    "m": "map",
    "l": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}
MAX_HISTORY = 100
MAX_TICKS_PER_COMMAND = 1000


class InputError(ValueError):
    """Raised when user input cannot be parsed or fails validation."""


class InputManager:
    """Reads and validates user commands.

    Attributes:
        reader: Callable used to read a line (defaults to ``input``).
        writer: Callable used to print messages (defaults to ``print``).
    """

    def __init__(self, reader: Callable[[str], str] = input,
                 writer: Callable[[str], None] = print) -> None:
        """Create an input manager.

        Args:
            reader: Callable accepting a prompt and returning a line.
            writer: Callable accepting a message to display.
        """
        self._reader = reader
        self._writer = writer
        self._history: List[str] = []

    @property
    def history(self) -> List[str]:
        """Copy of the recent command history, oldest first."""
        return list(self._history)

    def read_line(self, prompt: str = "dispatch> ") -> Optional[str]:
        """Read one line of input.

        Returns:
            The raw line, or None when input has ended.
        """
        try:
            return self._reader(prompt)
        except (EOFError, KeyboardInterrupt):
            return None

    def add_history(self, line: str) -> None:
        """Remember an executed command, keeping at most ``MAX_HISTORY`` entries."""
        self._history.append(line)
        if len(self._history) > MAX_HISTORY:
            del self._history[0]

    def resolve_command(self, line: str) -> Tuple[str, List[str]]:
        """Parse a raw line into a canonical command name and arguments.

        Supports aliases (``s`` for ``start``), ``!!`` for the last command and
        ``!N`` for history entry N.

        Args:
            line: Raw user input.

        Returns:
            Tuple of (command name, argument tokens). The name is empty for blank input.

        Raises:
            InputError: If the command is unknown or a history reference is invalid.
        """
        text = line.strip()
        if not text:
            return "", []
        if text.startswith("!"):
            reference = text[1:].strip()
            if not self._history:
                raise InputError("No command history is available yet.")
            if reference in ("", "!"):
                text = self._history[-1]
            elif reference.isdigit():
                index = int(reference)
                if not 1 <= index <= len(self._history):
                    raise InputError(f"History entry {index} does not exist.")
                text = self._history[index - 1]
            else:
                raise InputError(f"Invalid history reference '{text}'.")
        parts = text.split()
        name = parts[0].lower()
        name = ALIASES.get(name, name)
        if name not in COMMANDS:
            raise InputError(f"Unknown command '{parts[0]}'. Type 'help' for the command list.")
        return name, parts[1:]

    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Parse and validate four coordinate tokens.

        Args:
            tokens: Tokens such as ``["100", "200", "300", "400"]``.

        Returns:
            The four integers.

        Raises:
            InputError: If the count, format, or range is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                f"Expected 4 integers (restaurant_x restaurant_y customer_x customer_y), "
                f"got {len(tokens)}."
            )
        values: List[int] = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                raise InputError(f"'{token}' is not an integer.") from None
        try:
            return order_model.validate_coordinates(values)
        except ValueError as exc:
            raise InputError(str(exc)) from None

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for order coordinates until valid input or cancellation.

        Returns:
            Validated coordinates, or None if the user cancels with a blank line.
        """
        size = config.setting("map_size")
        self._writer(f"Enter restaurant_x restaurant_y customer_x customer_y (0-{size}), "
                     "or press Enter to cancel.")
        while True:
            line = self.read_line("start> ")
            if line is None or not line.strip():
                return None
            try:
                return self.parse_coordinates(line.split())
            except InputError as exc:
                self._writer(f"Invalid input: {exc} Please try again.")

    def parse_tick_count(self, tokens: Sequence[str]) -> int:
        """Parse the optional tick count argument of the ``tick`` command.

        Raises:
            InputError: If the argument is not a positive integer within the limit.
        """
        if not tokens:
            return 1
        if len(tokens) > 1:
            raise InputError("The tick command accepts at most one number.")
        try:
            count = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer.") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise InputError(f"Tick count must be between 1 and {MAX_TICKS_PER_COMMAND}.")
        return count
