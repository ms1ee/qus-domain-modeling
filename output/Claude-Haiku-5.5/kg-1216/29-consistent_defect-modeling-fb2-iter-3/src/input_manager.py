"""Command parsing, shortcut resolution and input validation."""

COMMANDS = (
    "start",
    "status",
    "orders",
    "riders",
    "map",
    "tick",
    "history",
    "help",
    "quit",
    "exit",
)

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

MIN_COORD = 0
MAX_COORD = 1000
MAX_TICKS_PER_COMMAND = 1000


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Parses user commands and validates their arguments.

    Attributes:
        command_history: Every accepted command line, in order.
    """

    def __init__(self):
        """Create an input manager with an empty command history."""
        self.command_history = []

    def read_line(self, prompt="dispatch> "):
        """Read one line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The raw input line without the trailing newline.

        Raises:
            EOFError: If the input stream is closed.
        """
        return input(prompt)

    def resolve(self, line):
        """Resolve a raw line into a command name and argument tokens.

        Supports shortcut keys (see ALIASES) and "!!" to repeat the last
        command. Accepted commands are appended to the history.

        Args:
            line: Raw user input.

        Returns:
            Tuple ``(command, args)`` where args is a list of strings.

        Raises:
            InputError: If the line is empty, "!!" has no history, or the
                command is unknown.
        """
        text = line.strip()
        if not text:
            raise InputError("Empty command. Type 'help' for the command list.")
        if text == "!!":
            if not self.command_history:
                raise InputError("No previous command to repeat.")
            text = self.command_history[-1]
        tokens = text.replace(",", " ").split()
        name = tokens[0].lower()
        command = ALIASES.get(name, name)
        if command not in COMMANDS:
            raise InputError(
                f"Unknown command '{tokens[0]}'. Type 'help' for the command list."
            )
        self.command_history.append(text)
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates.

        Args:
            tokens: List of strings: restaurant_x restaurant_y customer_x customer_y.

        Returns:
            List of four ints.

        Raises:
            InputError: On wrong count, non-integer values or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected 4 integer coordinates: restaurant_x restaurant_y "
                f"customer_x customer_y (got {len(tokens)})."
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer coordinate.") from None
            if value < MIN_COORD or value > MAX_COORD:
                raise InputError(
                    f"Coordinate {value} is outside the valid range "
                    f"{MIN_COORD}-{MAX_COORD}."
                )
            values.append(value)
        return values

    @staticmethod
    def parse_tick_count(tokens):
        """Parse the optional tick count argument of the tick command.

        Args:
            tokens: Argument tokens. Empty means one tick.

        Returns:
            Positive integer number of ticks.

        Raises:
            InputError: If the value is not a positive integer within limits.
        """
        if not tokens:
            return 1
        if len(tokens) > 1:
            raise InputError("Usage: tick [count]")
        try:
            count = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer tick count.") from None
        if count < 1 or count > MAX_TICKS_PER_COMMAND:
            raise InputError(
                f"Tick count must be between 1 and {MAX_TICKS_PER_COMMAND}."
            )
        return count
