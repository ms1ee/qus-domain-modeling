"""Command parsing, input validation and command history."""

import logging
from typing import Callable, List, Optional, Sequence, Tuple

from order import validate_order_coordinates

try:  # Enables arrow-key editing and history where the platform supports it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

MAX_STEP = 1000

ALIASES = {
    "a": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
    "": "step",
}


class InputManager:
    """Read, parse and validate user commands."""

    def __init__(self, reader: Callable[[str], str] = input, max_history: int = 100) -> None:
        """Create the input handler.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
            max_history: Number of commands kept in memory.
        """
        self._reader = reader
        self._history: List[str] = []
        self._max_history = max_history

    def read_line(self, prompt: str) -> str:
        """Read one line from the user and record it in history.

        Args:
            prompt: Prompt text.

        Returns:
            str: The stripped input line.

        Raises:
            EOFError: When input is closed.
        """
        line = self._reader(prompt).strip()
        if line:
            self._history.append(line)
            if len(self._history) > self._max_history:
                del self._history[0]
        return line

    def history(self) -> List[str]:
        """Return the recent command history.

        Returns:
            list[str]: Commands, oldest first.
        """
        return list(self._history)

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a command name and arguments.

        Args:
            line: Raw input line.

        Returns:
            tuple[str, list[str]]: Canonical command name and argument tokens.
        """
        tokens = line.split()
        if not tokens:
            return "step", []
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        return name, tokens[1:]

    @staticmethod
    def parse_step_count(args: Sequence[str]) -> int:
        """Parse the optional tick count for the ``step`` command.

        Args:
            args: Argument tokens.

        Returns:
            int: Number of ticks (1 to MAX_STEP).

        Raises:
            ValueError: If the argument is not an integer in range.
        """
        if not args:
            return 1
        try:
            count = int(args[0])
        except ValueError as exc:
            raise ValueError(f"'{args[0]}' is not an integer") from exc
        if not 1 <= count <= MAX_STEP:
            raise ValueError(f"step count must be between 1 and {MAX_STEP}")
        return count

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse and validate four order coordinate tokens.

        Args:
            tokens: Tokens ``restaurant_x restaurant_y customer_x customer_y``.

        Returns:
            list[int]: Validated coordinates.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError("please enter exactly 4 integers: restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError as exc:
                raise ValueError(f"'{token}' is not an integer") from exc
        return validate_order_coordinates(values)

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Prompt repeatedly until valid coordinates are entered.

        Returns:
            list[int] or None: Coordinates, or None if the user cancels with a
            blank line.
        """
        prompt = "Enter restaurant_x restaurant_y customer_x customer_y (blank to cancel): "
        while True:
            line = self.read_line(prompt)
            if not line:
                return None
            try:
                return self.parse_coordinates(line.split())
            except ValueError as exc:
                print(f"Invalid input: {exc}. Please try again.")
