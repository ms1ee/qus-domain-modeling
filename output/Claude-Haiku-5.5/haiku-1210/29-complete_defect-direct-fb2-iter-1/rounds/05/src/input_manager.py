"""Command parsing, shortcut keys, command history and input validation."""

import logging
from typing import Callable, List, Optional, Tuple

try:  # Enables line editing and history on platforms that support readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - e.g. Windows without pyreadline
    readline = None

logger = logging.getLogger(__name__)

MAP_SIZE = 800
COORDINATE_LABELS = (
    "Restaurant X",
    "Restaurant Y",
    "Customer X",
    "Customer Y",
)
COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        history: Every non-empty command line entered so far.
    """

    def __init__(self, reader: Callable[[str], str] = input,
                 writer: Callable[..., None] = print) -> None:
        """Create the input manager.

        Args:
            reader: Function used to read a line (defaults to ``input``).
            writer: Function used to print messages.
        """
        self._reader = reader
        self._writer = writer
        self.history: List[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read a raw line from the user.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The entered line without trailing newline.

        Raises:
            EOFError: If the input stream is closed.
        """
        return self._reader(prompt)

    def read_command(self) -> Tuple[str, List[str]]:
        """Read and parse one command.

        Returns:
            Tuple ``(command_name, arguments)``. End of input yields
            ``("exit", [])``.
        """
        try:
            line = self.read_line("> ")
        except EOFError:
            return "exit", []
        stripped = line.strip()
        if not stripped:
            return "", []
        self.history.append(stripped)
        return self.parse_command(stripped)

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a normalised name and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple ``(command_name, arguments)`` with aliases resolved.
        """
        parts = line.strip().split()
        if not parts:
            return "", []
        name = parts[0].lower()
        return COMMAND_ALIASES.get(name, name), parts[1:]

    @staticmethod
    def parse_coordinate(text: str) -> int:
        """Parse and validate a single coordinate.

        Args:
            text: Text typed by the user.

        Returns:
            Integer coordinate in the range 0-800.

        Raises:
            ValueError: If the text is not an integer or is out of range.
        """
        try:
            value = int(text)
        except (TypeError, ValueError):
            raise ValueError(f"'{text}' is not an integer") from None
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"{value} is outside the range 0-{MAP_SIZE}")
        return value

    @classmethod
    def parse_order_coordinates(cls, tokens: List[str]) -> List[int]:
        """Validate the four order coordinates given on the command line.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count or any value is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        return [cls.parse_coordinate(token) for token in tokens]

    def prompt_order_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for the four order coordinates.

        Entering a blank line at any prompt cancels the order.

        Returns:
            List of four validated integers, or None if cancelled.
        """
        values: List[int] = []
        for label in COORDINATE_LABELS:
            while True:
                raw = self.read_line(f"{label} (0-{MAP_SIZE}): ").strip()
                if not raw:
                    return None
                try:
                    values.append(self.parse_coordinate(raw))
                    break
                except ValueError as exc:
                    self._writer(f"Invalid input: {exc}. Please try again.")
        return values
