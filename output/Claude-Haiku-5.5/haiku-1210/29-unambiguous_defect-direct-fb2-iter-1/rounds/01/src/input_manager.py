"""Command parsing, shortcut resolution and input validation."""

import logging
from typing import Callable, List, Optional, Tuple

from path_planner import MAP_MAX

LOGGER = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = MAP_MAX
MAX_TICK_STEP = 10000

COMMANDS = (
    "start", "status", "orders", "riders", "map", "tick",
    "save", "check", "history", "help", "quit", "exit",
)

ALIASES = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "c": "check",
    "y": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

COORD_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


class InputError(ValueError):
    """Raised when user input cannot be accepted."""


class InputManager:
    """Parses commands, validates user input and manages readline history."""

    def __init__(self) -> None:
        """Create the manager and enable readline history when available."""
        self.history_enabled = self._setup_readline()

    @staticmethod
    def _setup_readline() -> bool:
        """Enable command history editing through readline when present.

        Returns:
            True if readline is available and configured.
        """
        try:
            import readline  # noqa: F401  (imported for side effects)
        except ImportError:
            return False
        try:
            import readline as rl
            rl.set_history_length(200)
        except Exception:  # pragma: no cover - platform specific
            return False
        return True

    @staticmethod
    def history_items() -> List[str]:
        """Return the command history collected by readline.

        Returns:
            List of previously entered lines (may be empty).
        """
        try:
            import readline as rl
        except ImportError:
            return []
        count = rl.get_current_history_length()
        return [rl.get_history_item(i + 1) or "" for i in range(count)]

    def read_line(self, prompt: str = "sim> ") -> str:
        """Read one line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The raw line without trailing newline.

        Raises:
            EOFError: At end of input.
        """
        return input(prompt)

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a line into a command name and arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command, args)``; command is "" for blank input.
        """
        parts = line.strip().split()
        if not parts:
            return "", []
        word = parts[0].lower()
        command = ALIASES.get(word, word)
        return command, parts[1:]

    def parse_integer(self, token: str, name: str) -> int:
        """Convert a token to an integer with a clear error message.

        Args:
            token: Text to convert.
            name: Field name used in error messages.

        Returns:
            Parsed integer.

        Raises:
            InputError: If the token is not an integer.
        """
        try:
            return int(token)
        except (TypeError, ValueError):
            raise InputError(f"{name} must be an integer, got {token!r}.")

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate the four order coordinates.

        Accepts whitespace or comma separated values.

        Args:
            tokens: Argument tokens (or whole lines).

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        flat: List[str] = []
        for piece in tokens:
            flat.extend(piece.replace(",", " ").split())
        if len(flat) != 4:
            raise InputError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x "
                f"customer_y), got {len(flat)}.")
        values = []
        for name, token in zip(COORD_NAMES, flat):
            value = self.parse_integer(token, name)
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(
                    f"{name} = {value} is out of range {COORD_MIN}-{COORD_MAX}.")
            values.append(value)
        return values

    def parse_tick_count(self, tokens: List[str]) -> int:
        """Parse the optional step count of the ``tick`` command.

        Args:
            tokens: Command arguments.

        Returns:
            Number of ticks (default 1).

        Raises:
            InputError: If the count is invalid.
        """
        if not tokens:
            return 1
        count = self.parse_integer(tokens[0], "tick count")
        if not 1 <= count <= MAX_TICK_STEP:
            raise InputError(f"tick count must be between 1 and {MAX_TICK_STEP}.")
        return count

    def prompt_coordinates(self, reader: Callable[[str], str]) -> Optional[List[int]]:
        """Interactively ask the user for four coordinates.

        Args:
            reader: Callable that reads a line given a prompt.

        Returns:
            Validated coordinates, or None if cancelled or input ended.
        """
        print("Enter: restaurant_x restaurant_y customer_x customer_y "
              "(integers 0-800), or 'cancel'.")
        while True:
            try:
                raw = reader("order> ")
            except EOFError:
                return None
            text = raw.strip()
            if text.lower() in ("cancel", "c", ""):
                if not text:
                    print("Please enter four integers or 'cancel'.")
                    continue
                return None
            try:
                return self.parse_coordinates([text])
            except InputError as exc:
                print(f"Invalid input: {exc} Try again.")
