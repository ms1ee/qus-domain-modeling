"""Command parsing, shortcut aliases, history and input validation."""

from typing import Callable, List, Optional, Tuple

try:  # Enables line editing and up/down history on supported platforms.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

COMMANDS = ("start", "status", "orders", "riders", "map", "tick", "save",
            "check", "history", "help", "quit", "exit")

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "c": "check",
    "hi": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

MIN_COORD = 0
MAX_COORD = 800
COORD_LABELS = (
    "Restaurant x",
    "Restaurant y",
    "Customer x",
    "Customer y",
)


class InputManager:
    """Parse user commands and validate coordinate input."""

    def __init__(self) -> None:
        """Create an input manager with an empty command history."""
        self.history: List[str] = []

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a raw input line into a canonical command and arguments.

        Args:
            line: The raw text entered by the user.

        Returns:
            ``(command, args)``. ``command`` is an empty string for blank
            input. Shortcut keys are expanded to full command names.
        """
        text = line.strip()
        tokens = text.split()
        if not tokens:
            return "", []
        self.history.append(text)
        name = tokens[0].lower()
        return ALIASES.get(name, name), tokens[1:]

    @staticmethod
    def validate_coordinate(token: str) -> int:
        """Convert one token to an integer coordinate in range 0-800.

        Args:
            token: Text entered by the user.

        Returns:
            The integer coordinate.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except (TypeError, ValueError):
            raise ValueError(f"'{token}' is not an integer") from None
        if not MIN_COORD <= value <= MAX_COORD:
            raise ValueError(
                f"coordinate {value} is out of range "
                f"{MIN_COORD}-{MAX_COORD}")
        return value

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate exactly four coordinate tokens.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The four validated integers.

        Raises:
            ValueError: If the count is wrong or any value is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        return [self.validate_coordinate(t) for t in tokens]

    def prompt_coordinates(
            self, reader: Callable[[str], str] = input) -> List[int]:
        """Interactively ask for the four coordinates, re-prompting on error.

        Args:
            reader: Function used to read a line (defaults to ``input``).

        Returns:
            The four validated integers.
        """
        values: List[int] = []
        for label in COORD_LABELS:
            while True:
                raw: Optional[str] = reader(
                    f"  {label} ({MIN_COORD}-{MAX_COORD}): ")
                try:
                    values.append(self.validate_coordinate((raw or "").strip()))
                    break
                except ValueError as exc:
                    print(f"  Invalid input: {exc}. Please try again.")
        return values
