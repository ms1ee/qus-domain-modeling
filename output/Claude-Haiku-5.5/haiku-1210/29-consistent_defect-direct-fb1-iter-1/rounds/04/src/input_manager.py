"""Command parsing, shortcut handling, history and input validation."""

import logging
from typing import Callable, List, Optional, Sequence, Tuple

logger = logging.getLogger("dispatch.input")

COORD_MIN = 0
COORD_MAX = 1000
COORD_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "tick": "tick", "t": "tick",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "save": "save",
    "history": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputManager:
    """Reads, parses and validates user commands."""

    def __init__(self, reader: Optional[Callable[[str], str]] = None,
                 writer: Optional[Callable[..., None]] = None) -> None:
        """Create an input manager.

        Args:
            reader: Function used to read a line (defaults to input).
            writer: Function used to print messages (defaults to print).
        """
        self._reader = reader or input
        self._writer = writer or print
        self.history: List[str] = []
        self._setup_readline()

    @staticmethod
    def _setup_readline() -> None:
        """Enable arrow-key line editing where readline is available."""
        try:
            import readline  # noqa: F401 - side effect enables line editing
        except ImportError:
            logger.debug("readline not available; line editing disabled")

    def read_line(self, prompt: str = "> ") -> str:
        """Read one raw line from the user, stripped of whitespace."""
        return self._reader(prompt).strip()

    def read_command(self) -> Tuple[str, List[str]]:
        """Read and parse one command, supporting '!!' to repeat the last one.

        Returns:
            A tuple (command_name, arguments). command_name is "" for blank input.
        """
        raw = self.read_line("dispatch> ")
        if raw == "!!":
            if not self.history:
                self._writer("No previous command to repeat.")
                return "", []
            raw = self.history[-1]
            self._writer(f"Repeating: {raw}")
        if raw:
            self.history.append(raw)
        return self.parse_command(raw)

    @staticmethod
    def parse_command(text: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            text: Raw command text.

        Returns:
            (command, args). Unknown words map to "unknown".
        """
        parts = text.split()
        if not parts:
            return "", []
        word = parts[0].lower()
        return COMMAND_ALIASES.get(word, "unknown"), parts[1:]

    @staticmethod
    def parse_one_coordinate(token: str) -> int:
        """Parse and validate a single coordinate token.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except (TypeError, ValueError):
            raise ValueError(f"'{token}' is not an integer") from None
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"coordinate {value} out of range {COORD_MIN}-{COORD_MAX}")
        return value

    @classmethod
    def parse_coordinates(cls, tokens: Sequence[str]) -> List[int]:
        """Parse exactly four integer coordinates.

        Args:
            tokens: restaurant_x, restaurant_y, customer_x, customer_y.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        return [cls.parse_one_coordinate(tok) for tok in tokens]

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively prompt for four coordinates with validation.

        Returns:
            The four integers, or None if the user cancels with a blank line.
        """
        values: List[int] = []
        for label in COORD_LABELS:
            while True:
                raw = self.read_line(f"  {label} ({COORD_MIN}-{COORD_MAX}, blank to cancel): ")
                if raw == "":
                    return None
                try:
                    values.append(self.parse_one_coordinate(raw))
                    break
                except ValueError as exc:
                    self._writer(f"Invalid input: {exc}. Please try again.")
        return values

    def show_history(self, limit: int = 20) -> None:
        """Print the most recent commands."""
        recent = self.history[-limit:]
        if not recent:
            self._writer("No command history.")
            return
        start = len(self.history) - len(recent) + 1
        for index, cmd in enumerate(recent, start=start):
            self._writer(f"  {index:>3}  {cmd}")
