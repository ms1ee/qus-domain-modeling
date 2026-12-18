"""Command parsing, input validation and command history."""

import logging
from typing import Callable, List, Tuple

try:  # enables line editing and arrow-key history where available
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - e.g. Windows without pyreadline
    readline = None

logger = logging.getLogger(__name__)

MAP_SIZE = 800
COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")
COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "exit": "quit",
}


class InputManager:
    """Reads lines from the user, parses commands and validates input.

    Attributes:
        history: Every non-empty command line entered, in order.
    """

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create the input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader
        self.history: List[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read one stripped line and record it in the history.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped input line (possibly empty).

        Raises:
            EOFError: If the input stream is closed.
        """
        line = self._reader(prompt).strip()
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a line into a normalised command name and arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command, args)``. The command is lower-cased and shortcut
            keys are expanded to full names.
        """
        parts = line.split()
        if not parts:
            return "", []
        command = parts[0].lower()
        return COMMAND_ALIASES.get(command, command), parts[1:]

    @staticmethod
    def parse_int(text: str, label: str) -> int:
        """Parse an integer token.

        Args:
            text: Token to parse.
            label: Field name used in error messages.

        Returns:
            The parsed integer.

        Raises:
            ValueError: If the token is not an integer.
        """
        try:
            return int(text)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} must be an integer, got '{text}'") from exc

    @staticmethod
    def validate_coordinate(value: int, label: str) -> int:
        """Check that a coordinate lies in the map range 0-800.

        Args:
            value: Coordinate value.
            label: Field name used in error messages.

        Returns:
            The validated value.

        Raises:
            ValueError: If the coordinate is outside the range.
        """
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"{label} {value} is out of range (0-{MAP_SIZE})")
        return value

    def parse_order_args(self, args: List[str]) -> List[int]:
        """Parse four coordinates given on the command line.

        Args:
            args: Tokens ``restaurant_x restaurant_y customer_x customer_y``.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(args) != 4:
            raise ValueError(
                "expected 4 coordinates: restaurant_x restaurant_y customer_x customer_y"
            )
        values: List[int] = []
        for text, label in zip(args, COORD_LABELS):
            values.append(self.validate_coordinate(self.parse_int(text, label), label))
        return values

    def prompt_order_coordinates(self) -> List[int]:
        """Interactively prompt for the four order coordinates.

        Invalid entries are reported and the prompt is repeated.

        Returns:
            List of four validated integers.

        Raises:
            EOFError: If the input stream is closed.
        """
        values: List[int] = []
        for label in COORD_LABELS:
            while True:
                text = self.read_line(f"  {label} (0-{MAP_SIZE}): ")
                try:
                    value = self.parse_int(text, label)
                    values.append(self.validate_coordinate(value, label))
                    break
                except ValueError as exc:
                    print(f"Invalid input: {exc}. Please try again.")
        return values
