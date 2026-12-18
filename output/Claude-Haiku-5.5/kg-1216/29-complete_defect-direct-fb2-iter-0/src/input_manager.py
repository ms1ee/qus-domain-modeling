"""Command parsing, shortcut resolution and input validation."""

from order_model import CoordinateError, validate_coordinate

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
    "x": "exit",
}

COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
            "save", "history", "help", "quit", "exit")


class InputError(Exception):
    """Raised when user input cannot be parsed or validated."""


class InputManager:
    """Parses command lines, resolves shortcuts and validates coordinates.

    Attributes:
        history: List of raw command lines entered in this session.
    """

    def __init__(self):
        """Create an input manager with an empty history."""
        self.history = []

    def enable_history(self):
        """Enable readline-based line editing and up-arrow history if available."""
        try:
            import readline  # noqa: F401  (Unix/macOS)
            readline.set_history_length(200)
        except ImportError:
            pass

    def record(self, line):
        """Store a raw command line in the session history."""
        if line.strip():
            self.history.append(line.strip())
            del self.history[:-200]

    def parse(self, line):
        """Split a command line into a canonical command and arguments.

        Commas are treated as separators, so ``start 1,2,3,4`` works.

        Args:
            line: Raw input line.

        Returns:
            Tuple (command, args). ``command`` is empty if the line is blank.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        command = SHORTCUTS.get(name, name)
        if command not in COMMANDS:
            raise InputError(f"unknown command '{tokens[0]}' (type 'help')")
        return command, tokens[1:]

    def parse_coordinates(self, tokens, prompt_func):
        """Return four validated integer coordinates.

        If fewer than four tokens are supplied, the user is prompted once.

        Args:
            tokens: Argument tokens following the 'start' command.
            prompt_func: Callable used to prompt for missing values.

        Returns:
            List of four ints: [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            InputError: If the count is wrong, a value is not an integer or
                a value is outside 0-800.
        """
        values = list(tokens)
        if len(values) < 4:
            extra = prompt_func(
                "Enter restaurant x y and customer x y (0-800): ")
            values.extend(extra.replace(",", " ").split())
        if len(values) != 4:
            raise InputError(
                f"expected 4 integers, got {len(values)}")
        result = []
        for token in values:
            try:
                number = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            try:
                result.append(validate_coordinate(number))
            except CoordinateError as exc:
                raise InputError(str(exc)) from None
        return result

    @staticmethod
    def parse_positive_int(tokens, default, maximum):
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens.
            default: Value used when no token is supplied.
            maximum: Upper bound for the value.

        Returns:
            Parsed integer in the range 1..maximum.

        Raises:
            InputError: If the token is not a valid integer in range.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= value <= maximum:
            raise InputError(f"value must be between 1 and {maximum}")
        return value
