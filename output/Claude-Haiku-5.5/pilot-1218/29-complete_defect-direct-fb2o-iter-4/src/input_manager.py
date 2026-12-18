"""Command parsing, shortcut resolution, history and input validation."""

import atexit
import logging
from typing import Callable, List, Optional, Tuple

from config import MAX_COORD, MIN_COORD
from order_model import COORD_LABELS, DispatchError, validate_coordinates

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputManager:
    """Reads commands, supports readline history and validates user input."""

    def __init__(self, history_file: str, input_fn: Callable[[str], str] = input) -> None:
        """Create the input manager.

        Args:
            history_file: Path used to persist command history (readline only).
            input_fn: Function used to read a line (injectable for testing).
        """
        self._input_fn = input_fn
        self._history_file = history_file
        self._readline = self._setup_history()

    def _setup_history(self):
        """Enable command history with readline when it is available."""
        try:
            import readline  # pylint: disable=import-outside-toplevel
        except ImportError:
            logger.info("readline not available; command history disabled")
            return None
        try:
            readline.read_history_file(self._history_file)
        except OSError:
            pass
        readline.set_history_length(500)
        atexit.register(self.save_history)
        return readline

    def save_history(self) -> None:
        """Persist the command history to the history file."""
        if self._readline is None:
            return
        try:
            self._readline.write_history_file(self._history_file)
        except OSError as exc:
            logger.warning("Could not save history: %s", exc)

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one raw line from the user.

        Args:
            prompt: Prompt text.

        Returns:
            The line as entered (EOFError propagates).
        """
        return self._input_fn(prompt)

    @staticmethod
    def parse_command(line: str) -> Tuple[Optional[str], List[str]]:
        """Split a line into a canonical command name and arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple (command name or None when blank, argument tokens).
        """
        tokens = line.strip().split()
        if not tokens:
            return None, []
        name = tokens[0].lower()
        name = COMMAND_ALIASES.get(name, name)
        return name, tokens[1:]

    @staticmethod
    def parse_integer(token: str, label: str) -> int:
        """Convert a token to an integer.

        Args:
            token: Text to convert.
            label: Field name used in error messages.

        Returns:
            The integer value.

        Raises:
            DispatchError: If the token is not an integer.
        """
        try:
            return int(token)
        except (TypeError, ValueError):
            raise DispatchError(f"{label} must be an integer, got '{token}'.") from None

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Parse and validate four coordinate tokens.

        Args:
            tokens: Exactly four tokens.

        Returns:
            Validated list of four integers.

        Raises:
            DispatchError: On wrong token count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise DispatchError(
                "start needs 4 coordinates: restaurant_x restaurant_y customer_x customer_y."
            )
        values = [self.parse_integer(t, label) for t, label in zip(tokens, COORD_LABELS)]
        return validate_coordinates(values)

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask for the four coordinates, retrying on invalid input.

        Returns:
            Validated list of four integers.

        Raises:
            DispatchError: If the user types 'cancel'.
        """
        values: List[int] = []
        for label in COORD_LABELS:
            while True:
                raw = self._input_fn(f"  {label} ({MIN_COORD}-{MAX_COORD}, or 'cancel'): ").strip()
                if raw.lower() == "cancel":
                    raise DispatchError("Order entry cancelled.")
                try:
                    value = self.parse_integer(raw, label)
                    if not MIN_COORD <= value <= MAX_COORD:
                        raise DispatchError(
                            f"{label} must be between {MIN_COORD} and {MAX_COORD}, got {value}."
                        )
                except DispatchError as exc:
                    print(f"  Invalid input: {exc} Please try again.")
                    continue
                values.append(value)
                break
        return values

    def collect_coordinates(self, tokens: List[str]) -> List[int]:
        """Return coordinates from arguments, or prompt for them when none were given.

        Args:
            tokens: Arguments following the ``start`` command.

        Returns:
            Validated list of four integers.
        """
        if not tokens:
            print("Enter the restaurant and customer grid coordinates (integers 0-800).")
            return self.prompt_coordinates()
        return self.parse_coordinates(tokens)

    def parse_ticks(self, tokens: List[str]) -> int:
        """Parse the optional tick count for the ``tick`` command.

        Args:
            tokens: Arguments following ``tick``.

        Returns:
            Number of ticks between 1 and 1000.

        Raises:
            DispatchError: If the count is invalid.
        """
        if not tokens:
            return 1
        count = self.parse_integer(tokens[0], "Tick count")
        if not 1 <= count <= 1000:
            raise DispatchError("Tick count must be between 1 and 1000.")
        return count
