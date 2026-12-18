"""Command parsing, input validation, and command history."""

import re

from grid import MAP_SIZE

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "step",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "e": "exit",
}

KNOWN_COMMANDS = (
    "start",
    "status",
    "orders",
    "riders",
    "map",
    "step",
    "help",
    "history",
    "quit",
    "exit",
)


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


def parse_coordinates(raw):
    """Parse and validate four integer coordinates.

    Args:
        raw: A string such as ``"100 200 300 400"`` or ``"100,200,300,400"``,
            or a list of tokens.

    Returns:
        List of four integers ``[restaurant_x, restaurant_y, customer_x,
        customer_y]``.

    Raises:
        InputError: If the count, type or range is invalid.
    """
    if isinstance(raw, str):
        tokens = [token for token in re.split(r"[\s,]+", raw.strip()) if token]
    else:
        tokens = list(raw)
    if len(tokens) != 4:
        raise InputError(
            "Expected 4 integer coordinates: restaurant_x restaurant_y "
            f"customer_x customer_y (got {len(tokens)})."
        )
    values = []
    for token in tokens:
        try:
            value = int(str(token))
        except ValueError:
            raise InputError(f"'{token}' is not an integer.")
        if not 0 <= value <= MAP_SIZE:
            raise InputError(f"Coordinate {value} is out of range 0-{MAP_SIZE}.")
        values.append(value)
    return values


class InputManager:
    """Reads and parses user commands.

    Attributes:
        command_history: Every accepted command line, in entry order.
    """

    def __init__(self, reader=input):
        """Create the input manager.

        Args:
            reader: Callable used to read a line (``input`` by default).
        """
        self._reader = reader
        self.command_history = []

    def read_line(self, prompt="> "):
        """Read one raw line, treating EOF or Ctrl-C as ``quit``.

        Args:
            prompt: Text shown before reading.

        Returns:
            The stripped input line.
        """
        try:
            line = self._reader(prompt)
        except EOFError:
            return "quit"
        except KeyboardInterrupt:
            print()
            return "quit"
        return line.strip()

    def read_command(self):
        """Read and parse one command.

        Supports ``!!`` to repeat the previous command.

        Returns:
            Tuple ``(command, args)``. ``command`` is an empty string for a
            blank line.

        Raises:
            InputError: If the command is unknown.
        """
        line = self.read_line()
        if line == "!!":
            if not self.command_history:
                raise InputError("No previous command to repeat.")
            line = self.command_history[-1]
            print(f"Repeating: {line}")
        if not line:
            return "", []
        self.command_history.append(line)
        parts = line.split()
        word = parts[0].lower()
        command = COMMAND_ALIASES.get(word, word)
        if command not in KNOWN_COMMANDS:
            raise InputError(f"Unknown command '{word}'. Type 'help' for the command list.")
        return command, parts[1:]

    def read_order_coordinates(self):
        """Prompt for and validate an order's four coordinates.

        Returns:
            List of four validated integers.

        Raises:
            InputError: If the input is invalid.
        """
        text = self.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y (0-800): "
        )
        return parse_coordinates(text)
