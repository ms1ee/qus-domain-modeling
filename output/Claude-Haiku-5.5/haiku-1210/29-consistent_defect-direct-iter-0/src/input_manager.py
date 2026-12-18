"""Command parsing, shortcut resolution, history and input validation."""

import logging
from typing import Callable, Dict, List, Optional, Sequence, Tuple

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger("dispatch.input")

COORD_MIN = 0
COORD_MAX = 1000

COMMAND_ALIASES: Dict[str, str] = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick", "wait": "tick",
    "save": "save",
    "history": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class CommandError(ValueError):
    """Raised when user input cannot be parsed or validated."""


class InputManager:
    """Reads, validates and parses commands from the user.

    Shortcut keys: ``s``, ``st``, ``o``, ``r``, ``m``, ``t``, ``h``, ``q``.
    History: ``!!`` repeats the last command, ``!n`` repeats command n,
    and ``history`` lists previous commands.
    """

    def __init__(self, reader: Callable[[str], str] = input,
                 writer: Callable[..., None] = print) -> None:
        """Create the input manager.

        Args:
            reader: Function used to read a line (default ``input``).
            writer: Function used to print messages (default ``print``).
        """
        self._reader = reader
        self._writer = writer
        self.history: List[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line, expanding history references.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The (possibly expanded) command text, stripped of whitespace.

        Raises:
            CommandError: If a history reference cannot be resolved.
        """
        raw = self._reader(prompt).strip()
        if raw == "!!":
            if not self.history:
                raise CommandError("no previous command in history")
            raw = self.history[-1]
        elif raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise CommandError(f"history entry {index} does not exist")
            raw = self.history[index - 1]
        if raw:
            self.history.append(raw)
        return raw

    @staticmethod
    def parse(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and its arguments.

        Args:
            line: Raw command text.

        Returns:
            Tuple ``(command, args)``; command is "" for blank input.

        Raises:
            CommandError: If the command is unknown.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        command = COMMAND_ALIASES.get(tokens[0].lower())
        if command is None:
            raise CommandError(f"unknown command '{tokens[0]}' (type 'help')")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse exactly four integer coordinates in the range 0-1000.

        Args:
            tokens: Four string tokens:
                restaurant_x, restaurant_y, customer_x, customer_y.

        Returns:
            List of four integers.

        Raises:
            CommandError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise CommandError(
                "expected 4 coordinates: restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise CommandError(f"'{token}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise CommandError(
                    f"coordinate {value} is outside the range {COORD_MIN}-{COORD_MAX}")
            values.append(value)
        return values

    @staticmethod
    def parse_count(tokens: Sequence[str], default: int = 1, maximum: int = 10000) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens (0 or 1 used).
            default: Value when no argument is given.
            maximum: Upper bound.

        Returns:
            The parsed count.

        Raises:
            CommandError: If the value is not a positive integer within bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise CommandError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= value <= maximum:
            raise CommandError(f"count must be between 1 and {maximum}")
        return value

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for four coordinates until valid or cancelled.

        Returns:
            List of four integers, or None if the user entered an empty line.
        """
        self._writer("Enter: restaurant_x restaurant_y customer_x customer_y "
                     "(0-1000, empty line to cancel)")
        while True:
            line = self._reader("coords> ").strip()
            if not line:
                return None
            try:
                return self.parse_coordinates(line.replace(",", " ").split())
            except CommandError as exc:
                self._writer(f"Invalid input: {exc}. Try again.")
