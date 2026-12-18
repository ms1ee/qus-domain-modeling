"""Command parsing, aliases, coordinate validation and command history."""

import logging

logger = logging.getLogger(__name__)

MAP_MIN = 0
MAP_MAX = 800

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
    "save": "save",
    "h": "help",
    "help": "help",
    "?": "help",
    "history": "history",
    "q": "quit",
    "quit": "quit",
    "exit": "quit",
}


def split_tokens(text):
    """Split user text on whitespace and/or commas."""
    return text.replace(",", " ").split()


class InputManager:
    """Reads user input and validates commands and coordinates.

    Command history is kept in ``history``. When the ``readline`` module is
    available (Linux/macOS), arrow keys also recall previous input.
    """

    def __init__(self, reader=None):
        """Create the manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader if reader is not None else input
        self.history = []
        try:
            import readline  # noqa: F401  (enables history navigation)
        except ImportError:
            logger.debug("readline not available; history navigation disabled")

    def read_line(self, prompt="> "):
        """Read one raw line from the user and strip surrounding whitespace.

        Raises:
            EOFError: When input is closed.
        """
        return self._reader(prompt).strip()

    def read_command(self, prompt="> "):
        """Read a command line and record it in the history if non-empty."""
        line = self.read_line(prompt)
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def resolve_command(token):
        """Map a command token or shortcut to its canonical name, or None."""
        return COMMAND_ALIASES.get(token.lower())

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List of four ints ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers but got {len(tokens)}: "
                "restaurant_x restaurant_y customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not MAP_MIN <= value <= MAP_MAX:
                raise ValueError(f"{value} is outside the range {MAP_MIN}-{MAP_MAX}")
            values.append(value)
        return values

    def prompt_coordinates(self, initial_tokens=None):
        """Obtain valid order coordinates, prompting until valid or cancelled.

        Args:
            initial_tokens: Optional tokens already typed with the command.

        Returns:
            List of four ints, or None if the user cancels with a blank line.
        """
        tokens = list(initial_tokens) if initial_tokens else None
        while True:
            if not tokens:
                print("Enter restaurant_x restaurant_y customer_x customer_y "
                      f"({MAP_MIN}-{MAP_MAX}), or press Enter to cancel.")
                line = self.read_line("coords> ")
                if not line:
                    return None
                tokens = split_tokens(line)
            try:
                return self.parse_coordinates(tokens)
            except ValueError as exc:
                print(f"Invalid input: {exc}. Please try again.")
                tokens = None

    @staticmethod
    def parse_int_argument(tokens, default, minimum, maximum):
        """Parse an optional integer argument within bounds.

        Raises:
            ValueError: If the token is not an integer or out of bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise ValueError(f"'{tokens[0]}' is not an integer") from None
        if not minimum <= value <= maximum:
            raise ValueError(f"{value} must be between {minimum} and {maximum}")
        return value
