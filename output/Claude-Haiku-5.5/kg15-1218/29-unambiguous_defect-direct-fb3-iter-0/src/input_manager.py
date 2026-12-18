"""Command parsing, coordinate validation and command history."""

import logging

import config

logger = logging.getLogger(__name__)

try:  # Enables line editing and up/down history on supported platforms.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

COMMANDS = {
    "start": "start",
    "status": "status",
    "orders": "orders",
    "riders": "riders",
    "map": "map",
    "step": "step",
    "run": "run",
    "save": "save",
    "load": "load",
    "history": "history",
    "help": "help",
    "quit": "quit",
    "exit": "quit",
}

SHORTCUTS = {
    "s": "start",
    "t": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "n": "step",
    "u": "run",
    "v": "save",
    "l": "load",
    "y": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "quit",
}


class InputManager:
    """Reads user input, resolves commands and validates coordinates."""

    def __init__(self, history_size=None):
        """Create the input manager.

        Args:
            history_size: Maximum number of remembered commands.
        """
        if history_size is None:
            history_size = config.get_setting("history_size")
        self.history_size = max(1, int(history_size))
        self.history = []

    def read_command(self, prompt="dispatch> "):
        """Read one raw line from the user and remember it.

        Args:
            prompt: Prompt text.

        Returns:
            str: The raw line (stripped of surrounding whitespace).

        Raises:
            EOFError: If the input stream is closed.
        """
        line = input(prompt).strip()
        if line and not line.startswith("!"):
            self.history.append(line)
            if len(self.history) > self.history_size:
                del self.history[0]
        return line

    def parse_command(self, line):
        """Resolve a raw line into a canonical command name and arguments.

        Supports full command names, single-letter shortcuts and history
        recall with ``!n`` (the n-th remembered command, 1-based).

        Args:
            line: Raw input line.

        Returns:
            tuple: ``(command_name, arguments)``. An empty line yields
            ``("", [])``. Unknown commands are returned as-is.

        Raises:
            ValueError: If a history reference is invalid.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        head = tokens[0].lower()
        args = tokens[1:]
        if head.startswith("!"):
            digits = head[1:]
            if not digits.isdigit():
                raise ValueError("History reference must look like !3")
            index = int(digits)
            if not 1 <= index <= len(self.history):
                raise ValueError(f"No history entry {index}")
            return self.parse_command(self.history[index - 1])
        if head in COMMANDS:
            return COMMANDS[head], args
        if head in SHORTCUTS:
            return SHORTCUTS[head], args
        return head, args

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four coordinate values for an order.

        Accepts ``x1 y1 x2 y2`` or ``x1,y1,x2,y2`` and the bracketed form
        ``[x1, y1, x2, y2]``.

        Args:
            tokens: A string or a list of string tokens.

        Returns:
            list[int]: ``[restaurant_x, restaurant_y, customer_x,
            customer_y]``.

        Raises:
            ValueError: If the count, type or range of values is invalid.
        """
        if isinstance(tokens, str):
            text = tokens
        else:
            text = " ".join(tokens)
        cleaned = (text.replace("[", " ").replace("]", " ")
                   .replace(",", " "))
        parts = cleaned.split()
        if len(parts) != 4:
            raise ValueError(
                "Expected four integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer")
            if not config.MAP_MIN <= value <= config.MAP_MAX:
                raise ValueError(
                    f"Coordinate {value} is outside the range "
                    f"{config.MAP_MIN}-{config.MAP_MAX}"
                )
            values.append(value)
        return values

    @staticmethod
    def parse_positive_int(tokens, default, maximum):
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument list.
            default: Value used when no argument is supplied.
            maximum: Largest accepted value.

        Returns:
            int: The parsed value.

        Raises:
            ValueError: If the argument is not an integer in range.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise ValueError(f"'{tokens[0]}' is not an integer")
        if not 1 <= value <= maximum:
            raise ValueError(f"Value must be between 1 and {maximum}")
        return value
