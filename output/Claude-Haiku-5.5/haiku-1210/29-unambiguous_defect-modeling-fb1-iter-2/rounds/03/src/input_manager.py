"""Command parsing, history handling and input validation."""

from geo import is_valid_coordinate

MAX_HISTORY = 200


class InputError(Exception):
    """Raised for malformed or invalid user input."""


class InputManager:
    """Reads, expands, records and parses user commands."""

    COMMAND_ALIASES = {
        "start": "start", "s": "start",
        "status": "status", "st": "status",
        "orders": "orders", "o": "orders",
        "riders": "riders", "r": "riders",
        "map": "map", "m": "map",
        "tick": "tick", "t": "tick",
        "save": "save", "v": "save",
        "history": "history", "hist": "history",
        "help": "help", "h": "help", "?": "help",
        "quit": "quit", "exit": "quit", "q": "quit",
    }

    def __init__(self, reader=None):
        """Create the manager.

        Args:
            reader: Callable used to read a line (defaults to :func:`input`).
        """
        self.command_history = []
        self._reader = reader or input

    def read_line(self, prompt):
        """Read one line; end-of-file is treated as ``quit``."""
        try:
            return self._reader(prompt)
        except EOFError:
            return "quit"

    def resolve(self, raw):
        """Expand history shortcuts ``!!`` and ``!N`` and return the line to run.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        line = raw.strip()
        if line == "!!":
            if not self.command_history:
                raise InputError("No previous command in history.")
            return self.command_history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                raise InputError(f"History entry {index} does not exist.")
            return self.command_history[index - 1]
        return line

    def record(self, line):
        """Append a command to the history (bounded in size)."""
        self.command_history.append(line)
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[: len(self.command_history) - MAX_HISTORY]

    def parse(self, line):
        """Split a line into ``(command, args)``.

        Returns:
            Tuple ``(command_name_or_None, list_of_argument_strings)``.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return None, []
        head = tokens[0].lower()
        command = self.COMMAND_ALIASES.get(head)
        if command is None:
            raise InputError(f"Unknown command '{head}'. Type 'help' for a list of commands.")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Sequence of strings (or ints).

        Returns:
            List of four ints.

        Raises:
            InputError: On wrong count, non-integer values or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y."
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise InputError(f"'{token}' is not an integer.") from None
            if not is_valid_coordinate(value):
                raise InputError(f"Coordinate {value} is outside the allowed range 0-800.")
            values.append(value)
        return values
