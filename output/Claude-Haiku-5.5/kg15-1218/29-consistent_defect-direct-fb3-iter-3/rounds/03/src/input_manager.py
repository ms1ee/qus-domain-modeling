"""Command parsing, shortcut handling, input validation and history."""

import logging
import re
from typing import Callable, List, Optional, Tuple

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 1000

COMMAND_ALIASES = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "u": "run",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

COMMANDS = (
    "start", "status", "orders", "riders", "map", "tick", "run",
    "save", "load", "history", "help", "quit", "exit",
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [n]  Create an order: restaurant then customer (0-1000)
  status [s]               Funds, riders and their state
  orders [o]               All orders with timing and distance
  riders [r]               Every rider status change log
  map [m]                  ASCII map of riders, restaurants and customers
  tick [n] [t]             Advance the simulation by n ticks (default 1)
  run [u]                  Advance until all assigned orders are delivered
  save [file]              Save state to JSON (default dispatch_state.json)
  load [file]              Load state from JSON
  history [hist]           Show previously entered commands
  help [h, ?]              Show this help
  quit [q] / exit [x]      Leave the program"""

_INT_PATTERN = re.compile(r"^[+-]?\d+$")


def _enable_readline() -> bool:
    """Enable line editing and up/down history when readline is available."""
    try:
        import readline  # noqa: F401  pylint: disable=unused-import
        return True
    except ImportError:
        return False


class InputManager:
    """Reads user input, parses commands and validates coordinates."""

    PROMPT = "dispatch> "
    COORD_LABELS = (
        "restaurant x",
        "restaurant y",
        "customer x",
        "customer y",
    )

    def __init__(
        self,
        reader: Callable[[str], str] = input,
        prompt: str = PROMPT,
        max_history: int = 100,
    ) -> None:
        """Create the input manager.

        Args:
            reader: Callable used to read a line (``input`` by default).
            prompt: Prompt string shown to the user.
            max_history: Maximum number of remembered commands.
        """
        self._reader = reader
        self._prompt = prompt
        self._max_history = max_history
        self._history: List[str] = []
        self.readline_enabled = _enable_readline()

    @property
    def history(self) -> List[str]:
        """Copy of the entered command history."""
        return list(self._history)

    def read_line(self) -> str:
        """Read one raw line from the user and record it in history.

        Raises:
            EOFError: If the input stream is closed.
        """
        line = self._reader(self._prompt)
        if line.strip():
            self._history.append(line.strip())
            if len(self._history) > self._max_history:
                del self._history[0]
        return line

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a raw line into a canonical command name and arguments.

        Args:
            line: Raw user input.

        Returns:
            Tuple ``(command_name, arguments)``; command name is empty for
            blank input.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        return COMMAND_ALIASES.get(word, word), tokens[1:]

    @staticmethod
    def parse_coordinate(token: str) -> int:
        """Convert one token to an integer coordinate in range 0-1000.

        Args:
            token: Text token from the user.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        text = str(token).strip()
        if not _INT_PATTERN.match(text):
            raise ValueError(f"'{token}' is not an integer")
        value = int(text)
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"coordinate {value} out of range {COORD_MIN}-{COORD_MAX}"
            )
        return value

    @classmethod
    def parse_coordinates(cls, tokens: List[str]) -> List[int]:
        """Validate exactly four coordinate tokens.

        Args:
            tokens: Four tokens ``[rx, ry, cx, cy]``.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                "start needs 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        return [cls.parse_coordinate(t) for t in tokens]

    def prompt_coordinates(
        self, reader: Optional[Callable[[str], str]] = None
    ) -> List[int]:
        """Interactively ask for the four coordinates, re-prompting on error.

        Args:
            reader: Optional alternative line reader.

        Returns:
            List of four validated integers.
        """
        read = reader or self._reader
        values: List[int] = []
        for label in self.COORD_LABELS:
            while True:
                raw = read(f"  {label} ({COORD_MIN}-{COORD_MAX}): ")
                try:
                    values.append(self.parse_coordinate(raw))
                    break
                except ValueError as exc:
                    print(f"Invalid input: {exc}. Please try again.")
        return values
