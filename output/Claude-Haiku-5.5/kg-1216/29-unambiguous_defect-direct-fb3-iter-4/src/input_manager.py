"""Command parsing, shortcut handling, history and input validation."""

import logging
from typing import List, Optional, Sequence, Tuple

import config

try:  # Enables line editing and history keys where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "s": "start",
    "t": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "n": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
    "hist": "history",
    "sv": "save",
}

REPEAT_SHORTCUT = "!!"


class InputManager:
    """Reads and validates user commands.

    Attributes:
        history: Every non-empty command line entered, in order.
    """

    def __init__(self, reader=input, writer=print) -> None:
        """Create an input manager.

        Args:
            reader: Callable used to read a line (default ``input``).
            writer: Callable used to print messages (default ``print``).
        """
        self._reader = reader
        self._writer = writer
        self.history: List[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read one raw line from the user.

        Raises:
            EOFError: If input is exhausted.
        """
        return self._reader(prompt)

    def expand(self, line: str) -> str:
        """Expand the ``!!`` shortcut into the previous command.

        Args:
            line: Raw input line.

        Returns:
            The line to execute.

        Raises:
            ValueError: If ``!!`` is used with no previous command.
        """
        if line.strip() == REPEAT_SHORTCUT:
            if not self.history:
                raise ValueError("there is no previous command to repeat")
            return self.history[-1]
        return line

    def add_history(self, line: str) -> None:
        """Record a non-empty command line in the history."""
        if line.strip():
            self.history.append(line.strip())

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a normalised command name and arguments.

        Args:
            line: Command line text.

        Returns:
            Tuple ``(command, args)``. ``command`` is empty for blank lines.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        head = tokens[0].lower()
        command = COMMAND_ALIASES.get(head, head)
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0..MAP_SIZE.

        Args:
            tokens: Textual tokens, e.g. ``["100", "200", "300", "400"]``.

        Returns:
            The four coordinates as integers.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x customer_y), got {len(tokens)}"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= config.MAP_SIZE:
                raise ValueError(
                    f"coordinate {value} is outside the allowed range 0-{config.MAP_SIZE}"
                )
            values.append(value)
        return values

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for the four order coordinates.

        Re-prompts until the input is valid. An empty line cancels.

        Returns:
            The validated coordinates, or None if the user cancelled.
        """
        prompt = (
            "Enter restaurant_x restaurant_y customer_x customer_y "
            f"(0-{config.MAP_SIZE}, empty line to cancel): "
        )
        while True:
            try:
                line = self.read_line(prompt)
            except EOFError:
                return None
            if not line.strip():
                return None
            try:
                return self.parse_coordinates(line.split())
            except ValueError as exc:
                self._writer(f"Invalid input: {exc}")
