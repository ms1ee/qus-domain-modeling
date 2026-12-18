"""Command parsing, shortcut keys, command history and input validation."""

from typing import List, Tuple

COORD_MIN = 0
COORD_MAX = 1000
MAX_TICK_COUNT = 1000

COMMANDS = {
    "start": "start",
    "s": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "history": "history",
    "hist": "history",
    "save": "save",
    "help": "help",
    "h": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}


class InputError(ValueError):
    """Raised when user input cannot be parsed or fails validation."""


class InputManager:
    """Reads, expands and validates user commands.

    Attributes:
        command_history: Every accepted command line, oldest first.
    """

    def __init__(self) -> None:
        self.command_history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one line from standard input.

        ``!!`` is expanded to the previous command. Non-empty lines are stored
        in the command history.

        Raises:
            EOFError: If input is closed.
            InputError: If ``!!`` is used without any prior command.
        """
        line = input(prompt).strip()
        if line == "!!":
            if not self.command_history:
                raise InputError("no previous command to repeat")
            line = self.command_history[-1]
        if line:
            self.command_history.append(line)
        return line

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("empty command")
        name = tokens[0].lower()
        command = COMMANDS.get(name)
        if command is None:
            raise InputError(f"unknown command '{name}'. Type 'help' for a list of commands.")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer coordinates.

        Args:
            tokens: Exactly four strings: restaurant_x restaurant_y customer_x customer_y.

        Returns:
            The four coordinates as integers.

        Raises:
            InputError: On wrong count, non-integer values or values outside 0-1000.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y "
                f"(got {len(tokens)})"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(
                    f"coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}"
                )
            values.append(value)
        return values

    @staticmethod
    def parse_tick_count(tokens: List[str]) -> int:
        """Parse the optional count argument of the ``tick`` command.

        Returns:
            A number between 1 and MAX_TICK_COUNT (defaults to 1).

        Raises:
            InputError: If the argument is not a valid positive integer.
        """
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= count <= MAX_TICK_COUNT:
            raise InputError(f"tick count must be between 1 and {MAX_TICK_COUNT}")
        return count
