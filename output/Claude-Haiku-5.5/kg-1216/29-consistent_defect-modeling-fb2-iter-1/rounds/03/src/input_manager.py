"""Input manager: command parsing, aliases, history and validation."""

import logging
import re

import config

try:  # Optional: enables line editing and arrow-key history when available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

LOGGER = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "s": "start",
    "start": "start",
    "st": "status",
    "status": "status",
    "o": "orders",
    "orders": "orders",
    "r": "riders",
    "riders": "riders",
    "m": "map",
    "map": "map",
    "t": "tick",
    "tick": "tick",
    "hist": "history",
    "history": "history",
    "save": "save",
    "h": "help",
    "help": "help",
    "q": "quit",
    "quit": "quit",
    "exit": "quit",
}

_SPLIT_PATTERN = re.compile(r"[\s,]+")


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        command_history: Every non-empty line entered by the user.
    """

    def __init__(self):
        self.command_history = []

    def read_line(self, prompt):
        """Read one line from standard input and record it in the history.

        Returns:
            str: The stripped line (may be empty).

        Raises:
            EOFError, KeyboardInterrupt: Propagated to the caller.
        """
        line = input(prompt).strip()
        if line:
            self.command_history.append(line)
        return line

    @staticmethod
    def split_tokens(text):
        """Split text on whitespace and/or commas into non-empty tokens."""
        return [t for t in _SPLIT_PATTERN.split(text.strip()) if t]

    def parse(self, line):
        """Parse a command line into a canonical command and its arguments.

        Args:
            line: The raw input line.

        Returns:
            tuple[str, list[str]]: Canonical command name (or the raw word if
            unknown) and the remaining tokens. ``("", [])`` for empty input.
        """
        tokens = self.split_tokens(line)
        if not tokens:
            return "", []
        word = tokens[0].lower()
        return COMMAND_ALIASES.get(word, word), tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer tokens: restaurant x/y and customer x/y.

        Args:
            tokens: List of strings.

        Returns:
            list[int]: The four validated coordinates.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected four integers: restaurant_x restaurant_y "
                f"customer_x customer_y (got {len(tokens)} value(s))"
            )
        values = []
        names = ("restaurant x", "restaurant y", "customer x", "customer y")
        for token, name in zip(tokens, names):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"{name} must be an integer, got '{token}'") from None
            if not config.COORD_MIN <= value <= config.COORD_MAX:
                raise ValueError(
                    f"{name} must be between {config.COORD_MIN} and "
                    f"{config.COORD_MAX}, got {value}"
                )
            values.append(value)
        return values

    @staticmethod
    def parse_positive_int(token, default=1, maximum=1000):
        """Parse an optional positive integer argument.

        Raises:
            ValueError: If the token is not a positive integer within limits.
        """
        if token is None:
            return default
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"'{token}' is not an integer") from None
        if not 1 <= value <= maximum:
            raise ValueError(f"value must be between 1 and {maximum}")
        return value
