"""Command parsing, shortcut handling, command history, and input validation."""

import logging
import re
from typing import Callable, List, Optional, Tuple

from config import MAP_SIZE

LOGGER = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "start": "start",
    "s": "status",
    "status": "status",
    "o": "orders",
    "orders": "orders",
    "r": "riders",
    "riders": "riders",
    "m": "map",
    "map": "map",
    "t": "tick",
    "tick": "tick",
    "h": "help",
    "help": "help",
    "history": "history",
    "q": "quit",
    "quit": "quit",
    "exit": "quit",
}

COORDINATE_PROMPT = "Enter restaurant_x restaurant_y customer_x customer_y (0-800): "


class InputManager:
    """Reads, parses, and validates user commands.

    Attributes:
        history: Previously entered commands, oldest first.
    """

    def __init__(
        self,
        reader: Callable[[str], str] = input,
        max_history: int = 100,
    ) -> None:
        """Create the input manager.

        Args:
            reader: Callable that displays a prompt and returns a line
                (defaults to built-in input; injectable for testing).
            max_history: Maximum number of commands kept in history.
        """
        self._reader = reader
        self._history: List[str] = []
        self._max_history = max_history
        self._enable_readline()

    @staticmethod
    def _enable_readline() -> None:
        """Enable line editing and up/down history when readline exists."""
        try:
            import readline  # noqa: F401  (imported for side effects)
        except ImportError:
            LOGGER.debug("readline unavailable; using in-memory history only")

    @property
    def history(self) -> List[str]:
        """A copy of the command history."""
        return list(self._history)

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read one command line, resolving history shortcuts.

        Shortcuts: ``!!`` repeats the last command, ``!n`` repeats the n-th
        history entry (1-based).

        Args:
            prompt: Prompt text.

        Returns:
            The command line to execute (may be empty).

        Raises:
            ValueError: If a history shortcut cannot be resolved.
        """
        raw = self._reader(prompt).strip()
        if raw == "!!":
            if not self._history:
                raise ValueError("no previous command to repeat")
            raw = self._history[-1]
            print(f"(repeating) {raw}")
        elif raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self._history):
                raise ValueError(f"no history entry {index}")
            raw = self._history[index - 1]
            print(f"(repeating) {raw}")
        if raw:
            self._add_history(raw)
        return raw

    def _add_history(self, line: str) -> None:
        """Append a command to history, trimming to the configured size."""
        self._history.append(line)
        if len(self._history) > self._max_history:
            del self._history[: len(self._history) - self._max_history]

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and its arguments.

        Args:
            line: Raw user input.

        Returns:
            Tuple (command, args). Command is "" for blank input and
            "unknown" when not recognised.
        """
        tokens = line.strip().split()
        if not tokens:
            return ("", [])
        word = tokens[0].lower()
        if word == "start":
            return ("start", tokens[1:])
        command = COMMAND_ALIASES.get(word)
        if command is None:
            return ("unknown", tokens)
        return (command, tokens[1:])

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate and convert four coordinates.

        Accepts whitespace-, comma-, or bracket-separated input such as
        ``100 200 300 400``, ``100,200,300,400`` or ``[100, 200, 300, 400]``.

        Args:
            tokens: Argument tokens.

        Returns:
            [restaurant_x, restaurant_y, customer_x, customer_y] as ints.

        Raises:
            ValueError: On wrong count, non-integer, or out-of-range values.
        """
        text = " ".join(tokens)
        parts = [p for p in re.split(r"[\s,\[\]()]+", text) if p]
        if len(parts) != 4:
            raise ValueError(
                f"expected 4 integer coordinates, got {len(parts)}"
            )
        values: List[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"coordinate {value} is out of range 0-{MAP_SIZE}"
                )
            values.append(value)
        return values

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask for the four order coordinates.

        Returns:
            Validated [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            ValueError: If the entered values are invalid.
        """
        line = self._reader(COORDINATE_PROMPT)
        return self.parse_coordinates(line.split())

    @staticmethod
    def parse_count(tokens: List[str], default: int = 1, maximum: int = 10000) -> int:
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens.
            default: Value used when no token is given.
            maximum: Largest accepted value.

        Returns:
            The parsed count.

        Raises:
            ValueError: If the token is not a positive integer within range.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise ValueError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= value <= maximum:
            raise ValueError(f"count must be between 1 and {maximum}")
        return value
