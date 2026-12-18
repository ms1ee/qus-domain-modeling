"""Command parsing, coordinate validation and command history."""

import logging
from typing import Callable, List, Optional, Sequence, Tuple

LOGGER = logging.getLogger("dispatch.input")

MIN_COORD = 0
MAX_COORD = 800


class InputManager:
    """Reads and validates user commands."""

    ALIASES = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "h": "help",
        "?": "help",
        "hist": "history",
        "sv": "save",
        "q": "quit",
        "e": "exit",
        "x": "exit",
    }

    def __init__(
        self,
        input_func: Optional[Callable[[str], str]] = None,
        max_history: int = 100,
    ) -> None:
        """Create the input manager.

        Args:
            input_func: Function used to read a line (defaults to ``input``).
            max_history: Maximum number of commands kept in history.
        """
        self._input = input_func or input
        self._history: List[str] = []
        self._max_history = max_history
        self._enable_readline()

    @staticmethod
    def _enable_readline() -> None:
        """Enable arrow-key editing and history where available."""
        try:
            import readline  # noqa: F401  (side effect: line editing)
        except ImportError:
            LOGGER.debug("readline not available; history shortcuts only")

    @property
    def history(self) -> List[str]:
        """A copy of the command history, oldest first."""
        return list(self._history)

    def _remember(self, line: str) -> None:
        """Store a command in history, bounded in size."""
        self._history.append(line)
        if len(self._history) > self._max_history:
            del self._history[: len(self._history) - self._max_history]

    def read_raw(self, prompt: str) -> str:
        """Read a raw line from the input function."""
        return self._input(prompt)

    def read_command(self, prompt: str = "> ") -> str:
        """Read a command line, resolving ``!!`` and ``!n`` shortcuts.

        Raises:
            EOFError: When input is closed.
        """
        line = self._input(prompt).strip()
        if line.startswith("!"):
            resolved = self.resolve_history(line)
            if resolved is None:
                raise ValueError(f"No history entry matches '{line}'")
            line = resolved
        if line:
            self._remember(line)
        return line

    def resolve_history(self, line: str) -> Optional[str]:
        """Resolve ``!!`` (last command) or ``!n`` (n-th command, 1-based)."""
        if line == "!!":
            return self._history[-1] if self._history else None
        digits = line[1:]
        if digits.isdigit():
            index = int(digits) - 1
            if 0 <= index < len(self._history):
                return self._history[index]
        return None

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical name and its arguments."""
        tokens = line.strip().lower().split()
        if not tokens:
            return "", []
        name = self.ALIASES.get(tokens[0], tokens[0])
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(
        text: str, lower: int = MIN_COORD, upper: int = MAX_COORD
    ) -> List[int]:
        """Parse four integer coordinates separated by spaces or commas.

        Args:
            text: Raw user text.
            lower: Minimum allowed coordinate.
            upper: Maximum allowed coordinate.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        parts = text.replace(",", " ").split()
        if len(parts) != 4:
            raise ValueError(
                "Expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values: List[int] = []
        for part in parts:
            try:
                values.append(int(part))
            except ValueError:
                raise ValueError(f"'{part}' is not an integer")
        for value in values:
            if not lower <= value <= upper:
                raise ValueError(
                    f"Coordinate {value} is out of range {lower}-{upper}"
                )
        return values

    def read_order_coordinates(
        self, prompt: str = "Enter restaurant_x restaurant_y customer_x customer_y: "
    ) -> List[int]:
        """Prompt for and validate an order's four coordinates."""
        return self.parse_coordinates(self._input(prompt))
