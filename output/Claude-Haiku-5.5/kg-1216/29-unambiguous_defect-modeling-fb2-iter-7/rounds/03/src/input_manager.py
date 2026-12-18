"""Command-line input parsing, validation, and command history."""

import logging

from order_model import validate_coordinates

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COMMANDS = {
    "start", "status", "orders", "riders", "map", "history",
    "help", "save", "quit", "exit",
}

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

MAX_HISTORY = 200


class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name.
        arguments: Remaining tokens after the command name.
        raw: The original text entered by the user.
    """

    def __init__(self, name, arguments=None, raw=""):
        """Create a command.

        Args:
            name: Canonical command name.
            arguments: Optional list of argument tokens.
            raw: Original input text.
        """
        self.name = name
        self.arguments = list(arguments or [])
        self.raw = raw

    def __repr__(self):
        """Return a debugging representation of the command."""
        return f"Command(name={self.name!r}, arguments={self.arguments!r})"


class InputManager:
    """Reads, parses, and validates user commands.

    Attributes:
        commandHistory: Previously executed command lines, oldest first.
    """

    def __init__(self):
        """Create an input manager with an empty history."""
        self.commandHistory = []

    def read_line(self, prompt="> "):
        """Read one line of input from the user.

        Args:
            prompt: Text shown before reading.

        Returns:
            The raw input line without the trailing newline.

        Raises:
            EOFError: If input is closed.
        """
        return input(prompt)

    def parse(self, line):
        """Parse a raw input line into a Command.

        Supports shortcut aliases, ``!!`` (repeat last command), and ``!n``
        (repeat history entry n, 1-based).

        Args:
            line: Raw input text.

        Returns:
            A Command, or None for a blank line.

        Raises:
            ValueError: If the command is unknown or the history reference
                is invalid.
        """
        text = (line or "").strip()
        if not text:
            return None
        head = text.split()[0].lower()

        if head == "!!":
            if not self.commandHistory:
                raise ValueError("No command in history to repeat")
            text = self.commandHistory[-1]
        elif head.startswith("!") and head[1:].isdigit():
            index = int(head[1:])
            if index < 1 or index > len(self.commandHistory):
                raise ValueError(f"No history entry {index}")
            text = self.commandHistory[index - 1]

        tokens = text.split()
        name = ALIASES.get(tokens[0].lower(), tokens[0].lower())
        if name not in COMMANDS:
            raise ValueError(
                f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
        return Command(name, tokens[1:], raw=text)

    def remember(self, text):
        """Append a command line to the history.

        Args:
            text: Command text that was executed.
        """
        if not text:
            return
        self.commandHistory.append(text)
        if len(self.commandHistory) > MAX_HISTORY:
            del self.commandHistory[0]

    def parse_coordinates(self, tokens):
        """Convert four text tokens into validated integer coordinates.

        Args:
            tokens: Four string tokens.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count, type, or range is invalid.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise ValueError("Expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
        return validate_coordinates(values)

    def prompt_coordinates(self):
        """Ask the user for four coordinates on a single line.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the entered values are invalid.
        """
        line = self.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y "
            "(0-800): ")
        return self.parse_coordinates(line.split())

    def validate_coordinates(self, values):
        """Validate a list of integer coordinates.

        Args:
            values: Sequence of four integers.

        Returns:
            The validated list.
        """
        return validate_coordinates(values)
