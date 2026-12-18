"""Command parsing, input validation, shortcuts, and command history."""

import logging
from typing import List, Optional, Tuple

from config import COORD_MAX, COORD_MIN

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Accept an order: restaurant then customer coordinates (0-800).
                           Without arguments you will be prompted for each value.
  status [st]              Funds, tick, and every rider with its state and orders.
  orders [o]               Details of all orders (distance, time taken, rider).
  riders [r]               Event log of every rider status change.
  map [m]                  ASCII map with riders, restaurants (S), customers (C).
  tick [n] [t]             Advance simulated time by n ticks (default 1).
  history [hist]           Show recent commands.   !! repeats last, !n repeats entry n.
  help [h, ?]              Show this help.
  quit [q, exit]           Save (if enabled) and exit.
Each command entry also advances the simulation by one tick."""


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads commands, parses them, validates coordinates, and tracks history."""

    COORD_LABELS = ("Restaurant X", "Restaurant Y", "Customer X", "Customer Y")

    def __init__(self, reader=None, history_limit: int = 100) -> None:
        """Create an input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``); a
                prompt string is passed to it. Useful for scripted sessions.
            history_limit: Maximum number of remembered commands.
        """
        self._reader = reader or input
        self._history: List[str] = []
        self._history_limit = history_limit
        self._enable_readline()

    @staticmethod
    def _enable_readline() -> None:
        """Enable arrow-key line editing and history when readline exists."""
        try:
            import readline  # noqa: F401  (side effect: enables editing)
        except ImportError:
            logger.debug("readline not available; line editing disabled")

    @property
    def history(self) -> List[str]:
        """Copy of the command history, oldest first."""
        return list(self._history)

    def read_line(self, prompt: str) -> Optional[str]:
        """Read one raw line; returns None on end-of-file."""
        try:
            return self._reader(prompt)
        except EOFError:
            return None

    def read_command(self) -> Optional[str]:
        """Read a command line, expanding history references.

        Returns:
            The normalised command string, an empty string for a blank line,
            or None at end of input.

        Raises:
            InputError: If a history reference is invalid.
        """
        line = self.read_line("dispatch> ")
        if line is None:
            return None
        line = line.strip()
        if line.startswith("!"):
            line = self._expand_history(line)
        if line:
            self._record(line)
        return line

    def _expand_history(self, token: str) -> str:
        """Expand '!!' or '!n' into a stored command."""
        if not self._history:
            raise InputError("history is empty")
        if token == "!!":
            return self._history[-1]
        try:
            index = int(token[1:])
        except ValueError as exc:
            raise InputError(f"invalid history reference '{token}'") from exc
        if not 1 <= index <= len(self._history):
            raise InputError(f"no history entry {index}")
        return self._history[index - 1]

    def _record(self, line: str) -> None:
        """Append a command to history, trimming the oldest entries."""
        self._history.append(line)
        if len(self._history) > self._history_limit:
            del self._history[: len(self._history) - self._history_limit]

    def render_history(self) -> str:
        """Return the history as numbered lines."""
        if not self._history:
            return "History is empty."
        return "\n".join(f"{i:>3}  {cmd}" for i, cmd in enumerate(self._history, 1))

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical name and its arguments.

        Args:
            line: Raw command text (already stripped and non-empty).

        Returns:
            Tuple ``(canonical_command, argument_tokens)``.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        name = tokens[0].lower()
        canonical = COMMAND_ALIASES.get(name)
        if canonical is None:
            raise InputError(f"unknown command '{name}'. Type 'help' for the command list.")
        return canonical, tokens[1:]

    @staticmethod
    def parse_coordinate(token: str, label: str = "coordinate") -> int:
        """Parse and range-check one coordinate token.

        Args:
            token: Text to parse.
            label: Name used in error messages.

        Returns:
            The integer value.

        Raises:
            InputError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except (TypeError, ValueError) as exc:
            raise InputError(f"{label} must be an integer, got '{token}'") from exc
        if not COORD_MIN <= value <= COORD_MAX:
            raise InputError(
                f"{label} {value} is out of range; allowed values are {COORD_MIN}-{COORD_MAX}"
            )
        return value

    @classmethod
    def parse_coordinates(cls, tokens: List[str]) -> List[int]:
        """Validate exactly four coordinate tokens.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            List of four validated integers.

        Raises:
            InputError: If the count or any value is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                f"start needs 4 integers (restaurant x y, customer x y); got {len(tokens)}"
            )
        return [cls.parse_coordinate(tok, label) for tok, label in zip(tokens, cls.COORD_LABELS)]

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for the four coordinates, retrying invalid entries.

        Returns:
            List of four integers, or None if the user cancels with an empty line
            or end-of-file.
        """
        values: List[int] = []
        for label in self.COORD_LABELS:
            while True:
                raw = self.read_line(f"{label} ({COORD_MIN}-{COORD_MAX}, empty to cancel): ")
                if raw is None or raw.strip() == "":
                    return None
                try:
                    values.append(self.parse_coordinate(raw.strip(), label))
                    break
                except InputError as exc:
                    print(f"Error: {exc}. Please try again.")
        return values

    @staticmethod
    def parse_positive_int(tokens: List[str], default: int, maximum: int) -> int:
        """Parse an optional count argument.

        Args:
            tokens: Argument tokens (empty means use ``default``).
            default: Value when no argument is given.
            maximum: Largest accepted value.

        Returns:
            The parsed count.

        Raises:
            InputError: If the argument is not an integer within 1..maximum.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError as exc:
            raise InputError(f"expected an integer, got '{tokens[0]}'") from exc
        if not 1 <= value <= maximum:
            raise InputError(f"value must be between 1 and {maximum}")
        return value
