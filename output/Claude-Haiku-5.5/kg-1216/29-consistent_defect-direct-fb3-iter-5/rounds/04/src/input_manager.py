"""Command parsing, shortcut resolution, history and input validation."""

import config


class CommandError(Exception):
    """Raised when user input is invalid or cannot be executed."""


class InputManager:
    """Reads commands, expands history references and validates arguments.

    Supported history references: ``!!`` (repeat last command) and ``!n``
    (repeat command number n as shown by the ``history`` command).

    Args:
        input_func: Function used to read a line (defaults to ``input``).
            Injectable for testing.
    """

    COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
                "save", "history", "help", "quit", "exit")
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
    }

    def __init__(self, input_func=input):
        self._input = input_func
        self.history = []

    def read_line(self, prompt=""):
        """Read one raw line from the user."""
        return self._input(prompt)

    def read_command(self, prompt="> "):
        """Read and parse one command line.

        Returns:
            Tuple (command_name, arguments). ``command_name`` is an empty
            string for blank input.

        Raises:
            CommandError: On invalid history references or unknown commands.
        """
        raw = self.read_line(prompt).strip()
        line = self.expand_history(raw)
        if not line:
            return "", []
        self.history.append(line)
        tokens = line.split()
        return self.resolve(tokens[0]), tokens[1:]

    def expand_history(self, line):
        """Expand ``!!`` and ``!n`` references into the stored command text."""
        if line == "!!":
            if not self.history:
                raise CommandError("No previous command in history.")
            return self.history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise CommandError(f"History entry {index} does not exist.")
            return self.history[index - 1]
        return line

    @classmethod
    def resolve(cls, token):
        """Map a command token or shortcut to a canonical command name.

        Raises:
            CommandError: If the token is not a known command.
        """
        name = token.lower()
        name = cls.ALIASES.get(name, name)
        if name not in cls.COMMANDS:
            raise CommandError(f"Unknown command '{token}'. Type 'help' for a list.")
        return name

    @staticmethod
    def parse_coordinates(tokens):
        """Parse four integer coordinates: restaurant x/y and customer x/y.

        Raises:
            CommandError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise CommandError("Expected 4 integers: restaurant_x restaurant_y "
                               "customer_x customer_y.")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise CommandError(f"'{token}' is not an integer.") from None
            if not config.COORD_MIN <= value <= config.COORD_MAX:
                raise CommandError(f"Coordinate {value} is out of range "
                                   f"{config.COORD_MIN}-{config.COORD_MAX}.")
            values.append(value)
        return values

    @staticmethod
    def parse_tick_count(tokens):
        """Parse the optional tick count for the ``tick`` command (default 1).

        Raises:
            CommandError: If the value is not an integer within 1..MAX.
        """
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise CommandError(f"'{tokens[0]}' is not an integer.") from None
        if not 1 <= count <= config.MAX_TICKS_PER_COMMAND:
            raise CommandError(f"Tick count must be between 1 and "
                               f"{config.MAX_TICKS_PER_COMMAND}.")
        return count
