"""Command parsing, shortcut resolution, history and input validation."""

import logging

import globalvar

logger = logging.getLogger("dispatch.input")


class CommandError(Exception):
    """Raised for malformed or unknown user input."""


class InputManager:
    """Parses user commands and validates coordinate input."""

    COMMANDS = (
        "start", "status", "orders", "riders", "map", "wait",
        "save", "history", "help", "quit", "exit",
    )

    SHORTCUTS = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "w": "wait",
        "v": "save",
        "hi": "history",
        "h": "help",
        "?": "help",
        "q": "quit",
        "x": "exit",
    }

    def __init__(self):
        """Create an input manager with an empty command history."""
        self._history = []

    @property
    def history(self):
        """List of previously entered command lines (oldest first)."""
        return list(self._history)

    def parse(self, line):
        """Parse one input line into a command name and argument tokens.

        Supports ``!!`` (repeat last command) and ``!N`` (repeat command N
        from the history listing) and shortcut keys.

        Args:
            line: Raw input text.

        Returns:
            Tuple (command_name, argument_list).

        Raises:
            CommandError: If the command is unknown or history is invalid.
        """
        text = line.strip()
        if text == "!!":
            if not self._history:
                raise CommandError("no previous command in history")
            text = self._history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self._history):
                raise CommandError(f"history entry {index} does not exist")
            text = self._history[index - 1]
        if not text:
            raise CommandError("empty command")
        self._history.append(text)
        tokens = text.replace(",", " ").split()
        raw_name = tokens[0].lower()
        name = self.SHORTCUTS.get(raw_name, raw_name)
        if name not in self.COMMANDS:
            raise CommandError(f"unknown command '{tokens[0]}'. Type 'help' for a list.")
        return name, tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of four strings:
                restaurant_x, restaurant_y, customer_x, customer_y.

        Returns:
            List of four ints.

        Raises:
            CommandError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise CommandError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        cfg = globalvar.get_value("config")
        low = int(cfg["coord_min"])
        high = int(cfg["map_size"])
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise CommandError(f"'{token}' is not an integer")
            if not low <= value <= high:
                raise CommandError(
                    f"coordinate {value} is out of range {low}-{high}"
                )
            values.append(value)
        return values
