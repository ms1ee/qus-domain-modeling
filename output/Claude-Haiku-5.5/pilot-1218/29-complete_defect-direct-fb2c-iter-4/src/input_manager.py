"""Command parsing, shortcut resolution, history and input validation."""

import re
from typing import List, Optional, Sequence, Tuple

from order_model import validate_coordinate

MAX_HISTORY = 100

COMMAND_ALIASES = {
    "start": ("start", "go", "g"),
    "status": ("status", "st"),
    "orders": ("orders", "o"),
    "riders": ("riders", "r"),
    "map": ("map", "m"),
    "tick": ("tick", "t"),
    "history": ("history", "hist"),
    "help": ("help", "h", "?"),
    "quit": ("quit", "q", "exit", "e"),
}

_ALIAS_LOOKUP = {alias: name for name, aliases in COMMAND_ALIASES.items()
                 for alias in aliases}


class InputError(ValueError):
    """Raised for invalid user input; the message is shown to the user."""


class InputManager:
    """Parses user input lines and validates coordinates.

    Supports command aliases, '!!' (repeat last), '!n' (repeat history entry n)
    and an in-memory command history.
    """

    def __init__(self, reader=input) -> None:
        """Create the input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self.reader = reader
        self.history: List[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one raw line from the user.

        Args:
            prompt: Text shown before reading.

        Returns:
            The entered line.

        Raises:
            EOFError: If the input stream is closed.
        """
        return self.reader(prompt)

    @staticmethod
    def canonical(name: str) -> Optional[str]:
        """Map a command name or alias to its canonical command name."""
        return _ALIAS_LOOKUP.get(name.lower())

    @staticmethod
    def tokenize(text: str) -> List[str]:
        """Split a line into tokens separated by whitespace or commas."""
        return [tok for tok in re.split(r"[\s,]+", text.strip()) if tok]

    def resolve(self, line: str) -> Optional[Tuple[str, List[str]]]:
        """Resolve a raw input line into a command and its arguments.

        Args:
            line: The raw line typed by the user.

        Returns:
            A tuple (command, args), or None for an empty line.

        Raises:
            InputError: If the command is unknown or history is invalid.
        """
        text = line.strip()
        if not text:
            return None
        if text == "!!":
            if not self.history:
                raise InputError("No command in history to repeat.")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if index < 1 or index > len(self.history):
                raise InputError("History entry %d does not exist." % index)
            text = self.history[index - 1]

        tokens = self.tokenize(text)
        command = self.canonical(tokens[0])
        if command is None:
            raise InputError("Unknown command '%s'. Type 'help' for a list."
                             % tokens[0])
        self.history.append(text)
        if len(self.history) > MAX_HISTORY:
            del self.history[0]
        return command, tokens[1:]

    @staticmethod
    def parse_integer(token: str) -> int:
        """Parse a token as an integer.

        Raises:
            InputError: If the token is not an integer.
        """
        try:
            return int(token)
        except ValueError:
            raise InputError("'%s' is not an integer." % token)

    def collect_coordinates(self, args: Sequence[str]) -> List[int]:
        """Obtain and validate the four order coordinates.

        If no arguments were given, the user is prompted for them.

        Args:
            args: Tokens following the 'start' command.

        Returns:
            [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            InputError: If the count, type or range of any value is invalid.
        """
        tokens = list(args)
        if not tokens:
            try:
                line = self.read_line(
                    "Coordinates (restaurant_x restaurant_y customer_x "
                    "customer_y): ")
            except EOFError:
                raise InputError("No coordinates provided.")
            tokens = self.tokenize(line)
        if len(tokens) != 4:
            raise InputError("Expected 4 integers "
                             "(restaurant_x restaurant_y customer_x customer_y), "
                             "got %d." % len(tokens))
        values = [self.parse_integer(tok) for tok in tokens]
        for value in values:
            if value < 0 or value > 800:
                raise InputError("Coordinate %d is outside the range 0-800."
                                 % value)
            try:
                validate_coordinate(value)
            except ValueError as exc:
                raise InputError(str(exc))
        return values
