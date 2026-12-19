"""Command parsing, input validation, shortcuts and command history."""

import logging

try:  # readline enables arrow-key history on platforms that support it
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 800
MAX_TICK_STEP = 10000

COMMANDS = {
    "start": "start [rx ry cx cy] - create an order and simulate its delivery",
    "status": "status - show funds, riders and their orders",
    "orders": "orders - list all orders with timing and assignment",
    "riders": "riders - show every recorded rider status change",
    "map": "map - show the ASCII map with riders and active orders",
    "tick": "tick [n] - advance the simulation by n ticks (default 1)",
    "save": "save [path] - save state to a JSON file",
    "history": "history - list previously entered commands",
    "help": "help - show this help message",
    "quit": "quit - exit the program",
    "exit": "exit - exit the program",
}

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
}


class CommandError(Exception):
    """Raised for invalid user input; the message is shown to the user."""


class InputManager:
    """Reads, expands, parses and validates user commands."""

    def __init__(self, max_history=100):
        """Create the manager.

        Args:
            max_history: Maximum number of remembered commands.
        """
        self.history = []
        self.max_history = max_history

    def read_line(self, prompt="dispatch> "):
        """Read one line, expanding '!!' and '!n' history references.

        Args:
            prompt: Prompt text.

        Returns:
            The command string (may be empty).

        Raises:
            CommandError: If a history reference is invalid.
        """
        raw = input(prompt).strip()
        if raw == "!!":
            if not self.history:
                raise CommandError("No previous command in history.")
            raw = self.history[-1]
        elif raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise CommandError(f"History entry {index} does not exist.")
            raw = self.history[index - 1]
        if raw:
            self._remember(raw)
        return raw

    def _remember(self, line):
        """Store a command in history, keeping at most max_history items."""
        self.history.append(line)
        if len(self.history) > self.max_history:
            del self.history[0]

    def parse(self, line):
        """Split a command line into (command, arguments).

        Shortcuts are expanded. Commas are treated as whitespace.

        Args:
            line: Raw input line.

        Returns:
            (command_name, list[str] arguments).

        Raises:
            CommandError: If the command is unknown.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            raise CommandError("Empty command.")
        name = tokens[0].lower()
        name = SHORTCUTS.get(name, name)
        if name not in COMMANDS:
            raise CommandError(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Parse and validate four coordinates.

        Args:
            tokens: Four string tokens [rx, ry, cx, cy].

        Returns:
            list[int] of validated values.

        Raises:
            CommandError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise CommandError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise CommandError(f"'{token}' is not an integer.") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise CommandError(
                    f"Coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}."
                )
            values.append(value)
        return values

    @staticmethod
    def parse_tick_count(tokens):
        """Parse the optional tick count argument of the 'tick' command."""
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise CommandError(f"'{tokens[0]}' is not an integer.") from None
        if not 1 <= count <= MAX_TICK_STEP:
            raise CommandError(f"Tick count must be between 1 and {MAX_TICK_STEP}.")
        return count
