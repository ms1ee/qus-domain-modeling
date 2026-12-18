"""Command parsing, shortcut resolution, history and input validation."""

import grid

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "step": "step", "n": "step", "tick": "step",
    "save": "save",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORD_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads lines, expands shortcuts and validates arguments."""

    def __init__(self, reader=input):
        """Create the manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader
        self.history = []

    def read_line(self, prompt):
        """Read one stripped line from the user.

        Args:
            prompt: Prompt text.

        Returns:
            str: The stripped input line.
        """
        return self._reader(prompt).strip()

    def expand(self, line):
        """Expand the '!!' shortcut into the previous command.

        Args:
            line: Raw input line.

        Returns:
            str: The expanded command line.

        Raises:
            InputError: If '!!' is used with empty history.
        """
        if line == "!!":
            if not self.history:
                raise InputError("No previous command to repeat.")
            return self.history[-1]
        return line

    def record(self, line):
        """Add a command to the history.

        Args:
            line: Expanded command line.
        """
        if line:
            self.history.append(line)

    def parse(self, line):
        """Split a command line into a canonical command and arguments.

        Args:
            line: Command line text.

        Returns:
            tuple[str, list[str]]: Canonical command name and argument tokens.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("Empty command.")
        command = COMMAND_ALIASES.get(tokens[0].lower())
        if command is None:
            raise InputError(f"Unknown command '{tokens[0]}'. Type 'help'.")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            tuple[tuple[int, int], tuple[int, int]]: Restaurant and customer
            points as raw (x, y) integers.

        Raises:
            InputError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise InputError("Expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y.")
        values = []
        for name, token in zip(COORD_NAMES, tokens):
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer ({name}).") from None
            if not grid.is_valid_coord(value):
                raise InputError(f"{name}={value} is out of range "
                                 f"0-{grid.MAP_SIZE}.")
            values.append(value)
        return (values[0], values[1]), (values[2], values[3])

    @staticmethod
    def parse_positive_int(token, name, maximum):
        """Parse a positive integer argument with an upper bound.

        Args:
            token: String token.
            name: Argument name for error messages.
            maximum: Largest accepted value.

        Returns:
            int: Parsed value.

        Raises:
            InputError: If the token is not an integer in range.
        """
        try:
            value = int(token)
        except ValueError:
            raise InputError(f"{name} must be an integer.") from None
        if not 1 <= value <= maximum:
            raise InputError(f"{name} must be between 1 and {maximum}.")
        return value
