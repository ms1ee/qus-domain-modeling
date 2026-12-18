"""Command parsing, shortcut keys, history and input validation."""

import config

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


COMMAND_ALIASES = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "x": "exit",
    "q": "quit",
}


class InputManager:
    """Reads, validates and parses user commands.

    Attributes:
        history: Ordered list of executed command lines.
    """

    PROMPT = "dispatch> "

    def __init__(self):
        """Create an input manager with empty history."""
        self.history = []

    def read_line(self, prompt=PROMPT):
        """Read one line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            str: The raw line entered by the user.
        """
        return input(prompt)

    def read_coordinates(self):
        """Prompt for the four coordinates of a new order.

        Returns:
            list[str]: Raw coordinate tokens.
        """
        line = self.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y: ")
        return line.replace(",", " ").split()

    def resolve_history(self, line):
        """Expand ``!!`` and ``!n`` history references.

        Args:
            line: Raw input line.

        Returns:
            str: The command to execute.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.history:
                raise InputError("no command history yet")
            return self.history[-1]
        if stripped.startswith("!") and stripped[1:].isdigit():
            index = int(stripped[1:])
            if 1 <= index <= len(self.history):
                return self.history[index - 1]
            raise InputError(f"no history entry {index}")
        return line

    def record(self, line):
        """Append a non-empty command line to the history."""
        if line.strip():
            self.history.append(line.strip())

    def format_history(self):
        """Return the numbered command history as text."""
        if not self.history:
            return "History is empty."
        return "\n".join(f"{i}: {cmd}"
                         for i, cmd in enumerate(self.history, start=1))

    @staticmethod
    def parse_command(line):
        """Split a command line into a canonical command and arguments.

        Commas are treated as whitespace, so ``start 1,2,3,4`` works.

        Args:
            line: Raw command line.

        Returns:
            tuple[str, list[str]]: Command name and argument tokens.

        Raises:
            InputError: If the line is empty.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            raise InputError("empty command")
        command = tokens[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of raw string tokens.

        Returns:
            list[int]: Restaurant x, y and customer x, y.

        Raises:
            InputError: If the count is wrong, a token is not an integer, or a
                value is outside 0-800.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected 4 integer coordinates: restaurant_x restaurant_y "
                f"customer_x customer_y (got {len(tokens)})")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise InputError(f"'{token}' is not an integer") from None
            if not 0 <= value <= config.MAP_SIZE:
                raise InputError(
                    f"coordinate {value} is outside 0-{config.MAP_SIZE}")
            values.append(value)
        return values

    @staticmethod
    def parse_optional_int(tokens, default, low, high, name):
        """Parse an optional integer argument within a range.

        Args:
            tokens: Argument tokens.
            default: Value used when no token is given.
            low: Minimum accepted value.
            high: Maximum accepted value.
            name: Name used in error messages.

        Returns:
            int: The parsed value.

        Raises:
            InputError: If the value is not an integer or out of range.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"{name} must be an integer") from None
        if not low <= value <= high:
            raise InputError(f"{name} must be between {low} and {high}")
        return value
