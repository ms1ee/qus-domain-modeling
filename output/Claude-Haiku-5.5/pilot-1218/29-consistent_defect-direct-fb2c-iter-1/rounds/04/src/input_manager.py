"""Command parsing, validation and input history."""
try:  # Optional: enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads user commands, expands history references and validates input.

    Attributes:
        history: List of accepted command lines in order entered.
    """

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
        "hi": "history",
        "q": "quit",
        "x": "exit",
    }

    COORD_MIN = 0
    COORD_MAX = 1000

    def __init__(self, reader=None):
        """Create the input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
                Injectable for testing.
        """
        self._reader = reader or input
        self.history = []

    def read_line(self, prompt="> "):
        """Read one line from the user, strip it and record it in history.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            The stripped input line (may be empty).
        """
        line = self._reader(prompt).strip()
        if line:
            self.history.append(line)
        return line

    def expand_history(self, line):
        """Expand a history reference such as ``!3`` into the stored command.

        Args:
            line: Raw input line.

        Returns:
            The original line, or the referenced historical command.

        Raises:
            InputError: If the history index is invalid.
        """
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"No history entry {index}.")
            return self.history[index - 1]
        return line

    def parse_command(self, line):
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Stripped command line.

        Returns:
            Tuple (command, args) where command is lowercase and resolved
            from shortcuts. Empty input yields ("", []).
        """
        parts = line.split()
        if not parts:
            return "", []
        command = parts[0].lower()
        command = self.SHORTCUTS.get(command, command)
        return command, parts[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens: List of string tokens.

        Returns:
            List of four integers [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            InputError: If the count, type or range of a value is invalid.
        """
        if len(tokens) != 4:
            raise InputError("Expected 4 integer coordinates: "
                             "restaurant_x restaurant_y customer_x customer_y "
                             f"(got {len(tokens)}).")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer.") from None
            if not self.COORD_MIN <= value <= self.COORD_MAX:
                raise InputError(f"Coordinate {value} is out of range "
                                 f"{self.COORD_MIN}-{self.COORD_MAX}.")
            values.append(value)
        return values

    def parse_positive_int(self, tokens, default, maximum):
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens.
            default: Value used when no token is supplied.
            maximum: Largest accepted value.

        Returns:
            Parsed integer.

        Raises:
            InputError: If the value is not an integer in [1, maximum].
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer.") from None
        if not 1 <= value <= maximum:
            raise InputError(f"Value must be between 1 and {maximum}.")
        return value
