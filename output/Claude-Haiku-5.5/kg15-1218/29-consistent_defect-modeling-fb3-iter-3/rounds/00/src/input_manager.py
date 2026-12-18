"""Command parsing and input validation."""

from constants import INPUT_MAX, INPUT_MIN

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
}

COMMANDS = frozenset(
    {"start", "status", "orders", "riders", "map", "tick", "save", "help", "quit", "exit"}
)


class InputError(ValueError):
    """Raised when user input is invalid; the message is shown to the user."""


class InputManager:
    """Parses command lines, supports shortcuts and command history.

    Attributes:
        command_history: List of accepted command lines, oldest first.
    """

    def __init__(self):
        """Create an input manager with an empty history."""
        self.command_history = []

    def parse_line(self, line):
        """Parse a command line into a (command, arguments) pair.

        Supports full command names, shortcut keys (e.g. 's' for start) and
        '!!' to repeat the previous command.

        Args:
            line: Raw line typed by the user.

        Returns:
            Tuple (command_name, list_of_argument_tokens).

        Raises:
            InputError: If the line is empty, refers to an empty history, or
                names an unknown command.
        """
        text = line.strip()
        if not text:
            raise InputError("Empty command.")
        if text == "!!":
            if not self.command_history:
                raise InputError("No previous command to repeat.")
            text = self.command_history[-1]
        tokens = text.replace(",", " ").split()
        word = tokens[0].lower()
        command = SHORTCUTS.get(word, word)
        if command not in COMMANDS:
            raise InputError(f"Unknown command '{tokens[0]}'. Type 'help' for the list.")
        self.command_history.append(text)
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate and convert four coordinate tokens to integers.

        Args:
            tokens: Sequence of string tokens.

        Returns:
            List of four integers in the range 0-1000.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer.") from None
            if not INPUT_MIN <= value <= INPUT_MAX:
                raise InputError(
                    f"Coordinate {value} is out of range ({INPUT_MIN}-{INPUT_MAX})."
                )
            values.append(value)
        return values

    @staticmethod
    def parse_positive_int(token, default, maximum):
        """Parse an optional positive integer argument.

        Args:
            token: Token string or None.
            default: Value used when token is None.
            maximum: Largest accepted value.

        Raises:
            InputError: If the token is not an integer within 1..maximum.
        """
        if token is None:
            return default
        try:
            value = int(token)
        except ValueError:
            raise InputError(f"'{token}' is not an integer.") from None
        if not 1 <= value <= maximum:
            raise InputError(f"Value must be between 1 and {maximum}.")
        return value
