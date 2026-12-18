"""Command parsing, validation and history for the CLI."""

from dataclasses import dataclass, field

from order_model import validate_coordinate
from config import MAX_HISTORY


@dataclass
class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name (e.g. "start").
        arguments: Remaining tokens.
    """

    name: str
    arguments: list = field(default_factory=list)


class InputManager:
    """Parses raw input lines into :class:`Command` objects."""

    ALIASES = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "h": "history",
        "?": "help",
        "q": "quit",
        "x": "exit",
    }
    COMMANDS = {
        "start", "status", "orders", "riders", "map", "tick",
        "history", "save", "help", "quit", "exit",
    }

    def __init__(self):
        """Create the manager with an empty command history."""
        self.command_history = []

    def parse(self, line):
        """Parse one input line.

        Supports aliases (e.g. 's' for start) and '!!' to repeat the last
        command. Successfully parsed lines are appended to the history.

        Args:
            line: Raw user input.

        Returns:
            A :class:`Command`.

        Raises:
            ValueError: On empty input, unknown command or missing history.
        """
        text = line.strip()
        if not text:
            raise ValueError("empty command")
        if text == "!!":
            if not self.command_history:
                raise ValueError("no previous command to repeat")
            text = self.command_history[-1]
        tokens = text.split()
        name = tokens[0].lower()
        name = self.ALIASES.get(name, name)
        if name not in self.COMMANDS:
            raise ValueError(f"unknown command '{tokens[0]}' (type 'help')")
        self.command_history.append(" ".join([name] + tokens[1:]))
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[0]
        return Command(name, tokens[1:])

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates.

        Accepts whitespace or comma separators.

        Args:
            tokens: Iterable of string tokens.

        Returns:
            List of four ints ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        cleaned = []
        for token in tokens:
            cleaned.extend(part for part in token.replace(",", " ").split() if part)
        if len(cleaned) != 4:
            raise ValueError(f"expected 4 integers, got {len(cleaned)}")
        values = []
        labels = ["restaurant x", "restaurant y", "customer x", "customer y"]
        for raw, label in zip(cleaned, labels):
            try:
                number = int(raw)
            except ValueError:
                raise ValueError(f"{label} must be an integer, got '{raw}'") from None
            values.append(validate_coordinate(number, label))
        return values
