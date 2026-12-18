"""Command parsing, aliases, history and input validation."""

import logging
from typing import Callable, List, Tuple

try:  # enables line editing and command-history recall where available
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

MIN_COORD = 0
MAX_COORD = 800

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "wait": "wait", "w": "wait", "t": "wait",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


def parse_command(line: str) -> Tuple[str, List[str]]:
    """Split a raw input line into a canonical command name and arguments.

    Args:
        line: Raw user input.

    Returns:
        Tuple ``(command_name, arguments)``.

    Raises:
        ValueError: If the line is empty or the command is unknown.
    """
    parts = line.replace(",", " ").split()
    if not parts:
        raise ValueError("empty command")
    name = COMMAND_ALIASES.get(parts[0].lower())
    if name is None:
        raise ValueError(f"unknown command '{parts[0]}'. Type 'help' for a list of commands.")
    return name, parts[1:]


class InputManager:
    """Reads user input and validates command arguments."""

    def __init__(self, reader: Callable[[str], str] = input, max_attempts: int = 3) -> None:
        """Create the input handler.

        Args:
            reader: Function used to read a line (injectable for testing).
            max_attempts: Attempts allowed when prompting for coordinates.
        """
        self._reader = reader
        self.max_attempts = max_attempts
        self.history: List[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read one stripped line and remember it in the history.

        Raises:
            EOFError: When input is closed.
        """
        line = self._reader(prompt).strip()
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Textual coordinate tokens.

        Returns:
            List of four integers.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not MIN_COORD <= value <= MAX_COORD:
                raise ValueError(f"coordinate {value} is outside {MIN_COORD}-{MAX_COORD}")
            values.append(value)
        return values

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask for the four order coordinates.

        Returns:
            Validated list of four integers.

        Raises:
            ValueError: After too many invalid attempts.
        """
        for _ in range(self.max_attempts):
            line = self.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: ")
            try:
                return self.parse_coordinates(line.replace(",", " ").split())
            except ValueError as exc:
                print(f"Invalid input: {exc}")
        raise ValueError("too many invalid coordinate attempts")

    def history_text(self) -> str:
        """Return the numbered list of commands entered this session."""
        if not self.history:
            return "No commands in history."
        return "\n".join(f"{i:>3}  {cmd}" for i, cmd in enumerate(self.history, 1))
