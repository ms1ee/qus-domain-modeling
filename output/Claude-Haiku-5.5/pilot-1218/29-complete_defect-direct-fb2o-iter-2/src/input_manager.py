"""Command parsing, shortcut keys, history and input validation."""

import re

try:  # Enables line editing and up/down history on platforms that support it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

MAP_MIN = 0
MAP_MAX = 800
MAX_HISTORY = 100

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history", "hist": "history",
    "save": "save",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputError(ValueError):
    """Raised for malformed commands or invalid user input."""


class InputManager:
    """Reads, parses and validates user commands."""

    def __init__(self, reader=input):
        """Create the input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader
        self.history = []

    def read_line(self, prompt):
        """Read one line from the user.

        Args:
            prompt: Prompt text.

        Returns:
            Stripped input line.
        """
        return self._reader(prompt).strip()

    def record(self, line):
        """Append a command to the bounded history list."""
        self.history.append(line)
        if len(self.history) > MAX_HISTORY:
            del self.history[0]

    def parse_command(self, line):
        """Parse a raw input line into a command name and arguments.

        Supports shortcut keys, ``!!`` (repeat last) and ``!n`` (repeat the
        n-th history entry).

        Args:
            line: Raw input text.

        Returns:
            Tuple ``(command, args)``; command is "" for blank input.

        Raises:
            InputError: For unknown commands or invalid history references.
        """
        text = line.strip()
        if not text:
            return "", []
        if text == "!!":
            if not self.history:
                raise InputError("No previous command to repeat.")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"No history entry {index}.")
            text = self.history[index - 1]

        parts = text.split()
        word = parts[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            raise InputError(
                f"Unknown command '{word}'. Type 'help' for the command list."
            )
        self.record(text)
        return command, parts[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four coordinate tokens.

        Args:
            tokens: Sequence of strings (commas or spaces allowed as
                separators when passed as a single string via
                :meth:`split_tokens`).

        Returns:
            List of four integers in 0-800.

        Raises:
            InputError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y."
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise InputError(f"'{token}' is not an integer.") from None
            if not MAP_MIN <= value <= MAP_MAX:
                raise InputError(
                    f"Coordinate {value} is out of range {MAP_MIN}-{MAP_MAX}."
                )
            values.append(value)
        return values

    @staticmethod
    def split_tokens(text):
        """Split free text on whitespace and/or commas.

        Args:
            text: Input text such as ``"100 200, 300 400"``.

        Returns:
            List of non-empty tokens.
        """
        return [t for t in re.split(r"[\s,]+", text.strip()) if t]
