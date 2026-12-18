"""Command parsing, validation and input history."""

import logging

from config import COORD_MAX, COORD_MIN

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "s": "start", "start": "start",
    "st": "status", "status": "status",
    "o": "orders", "orders": "orders",
    "r": "riders", "riders": "riders",
    "m": "map", "map": "map",
    "w": "wait", "wait": "wait",
    "save": "save",
    "h": "help", "help": "help",
    "hist": "history", "history": "history",
    "q": "quit", "quit": "quit", "exit": "quit",
}


class InputManager:
    """Reads, expands and parses user commands."""

    def __init__(self, input_func=input):
        """Create the input manager.

        Args:
            input_func (callable): Function used to read a line of text.
        """
        self.command_history = []
        self._input = input_func

    def read_line(self, prompt="> "):
        """Read one line from the user and record it in the history.

        Args:
            prompt (str): Prompt text.

        Returns:
            str: Stripped input line.
        """
        line = self._input(prompt).strip()
        if line:
            self.command_history.append(line)
        return line

    def expand_history(self, line):
        """Expand history shortcuts ``!!`` and ``!n``.

        Args:
            line (str): Raw input line.

        Returns:
            str: The expanded command.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        if line == "!!":
            if len(self.command_history) < 2:
                raise ValueError("no previous command to repeat")
            return self.command_history[-2]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                raise ValueError(f"no history entry {index}")
            return self.command_history[index - 1]
        return line

    def parse_command(self, line):
        """Split a command line into a canonical name and arguments.

        Args:
            line (str): Command text.

        Returns:
            tuple: (command name or None, list of argument tokens).
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return None, []
        name = tokens[0].lower()
        return COMMAND_ALIASES.get(name, "unknown"), tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens (list[str]): restaurant_x, restaurant_y, customer_x, customer_y.

        Returns:
            list[int]: Validated coordinates.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"'{token}' is out of range {COORD_MIN}-{COORD_MAX}"
                )
            values.append(value)
        return values

    def parse_positive_int(self, tokens, default=1, maximum=1000):
        """Parse an optional positive integer argument.

        Args:
            tokens (list[str]): Argument tokens.
            default (int): Value used when no token is supplied.
            maximum (int): Upper bound.

        Returns:
            int: Parsed value.

        Raises:
            ValueError: If the value is not a positive integer within bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise ValueError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= value <= maximum:
            raise ValueError(f"value must be between 1 and {maximum}")
        return value
