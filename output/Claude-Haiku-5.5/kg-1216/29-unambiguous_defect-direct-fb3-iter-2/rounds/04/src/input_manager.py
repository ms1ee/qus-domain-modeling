"""Command parsing, validation and history for the command-line interface."""

import re

import config


class CommandError(Exception):
    """Raised when a user command cannot be understood."""


class InputManager:
    """Parses commands, validates coordinates and keeps command history.

    Shortcut keys: s=status, o=orders, r=riders, m=map, t=tick, n=start,
    h or ?=help, q=quit, x=exit. History: '!!' repeats the last command,
    '!n' repeats the n-th command in the history list.
    """

    ALIASES = {
        "s": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "n": "start",
        "h": "help",
        "?": "help",
        "q": "quit",
        "x": "exit",
    }

    COMMANDS = (
        "start", "status", "orders", "riders", "map", "tick",
        "save", "load", "history", "help", "quit", "exit",
    )

    def __init__(self, reader=input):
        """Create an input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader
        self.history = []

    def read_line(self, prompt=""):
        """Read one line from the user and strip surrounding whitespace."""
        return self._reader(prompt).strip()

    def resolve(self, line):
        """Parse a raw input line into a command name and arguments.

        Args:
            line: Raw text entered by the user.

        Returns:
            Tuple (command, args). ``command`` is None for empty input.

        Raises:
            CommandError: If the command or history reference is invalid.
        """
        line = line.strip()
        if not line:
            return None, []
        if line.startswith("!"):
            line = self._expand_history(line)
        self.history.append(line)
        tokens = line.split()
        name = tokens[0].lower()
        name = self.ALIASES.get(name, name)
        if name not in self.COMMANDS:
            raise CommandError(f"unknown command '{tokens[0]}'. Type 'help'.")
        return name, tokens[1:]

    def _expand_history(self, line):
        """Expand '!!' or '!n' into a command from the history."""
        if not self.history:
            raise CommandError("command history is empty")
        if line == "!!":
            return self.history[-1]
        body = line[1:]
        if body.isdigit():
            index = int(body)
            if 1 <= index <= len(self.history):
                return self.history[index - 1]
        raise CommandError(f"no history entry for '{line}'")

    @staticmethod
    def parse_coordinates(tokens):
        """Parse four integer coordinates from command arguments.

        Accepts whitespace, comma or bracket separated values, for example
        ``100 200 300 400`` or ``[100, 200, 300, 400]``.

        Args:
            tokens: List of string tokens.

        Returns:
            List of four integers in 0..MAP_SIZE.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        text = " ".join(tokens).replace("[", " ").replace("]", " ")
        parts = [p for p in re.split(r"[\s,]+", text) if p]
        if len(parts) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x "
                f"customer_y), got {len(parts)}")
        values = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
            if not 0 <= value <= config.MAP_SIZE:
                raise ValueError(
                    f"coordinate {value} out of range 0-{config.MAP_SIZE}")
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Prompt the user for four coordinates and validate them.

        Returns:
            List of four integers.
        """
        text = self.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y "
            "(0-800): ")
        return self.parse_coordinates(text.split())
