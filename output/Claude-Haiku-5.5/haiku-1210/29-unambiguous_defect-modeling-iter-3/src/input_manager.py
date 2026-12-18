"""Command parsing, shortcut resolution and input validation."""

from globalvar import MAP_SIZE

COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
            "save", "history", "help", "quit", "exit")

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

MAX_HISTORY = 100


class InputError(ValueError):
    """Raised for malformed or invalid user input."""


class InputManager:
    """Reads, resolves and validates user commands.

    Attributes:
        command_history: Chronological list of accepted raw command strings.
    """

    def __init__(self, reader=input):
        """Create an input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self.command_history = []
        self._reader = reader

    def read_command(self, prompt="dispatch> "):
        """Read one raw line from the user, stripped of surrounding spaces."""
        return self._reader(prompt).strip()

    def resolve(self, raw):
        """Expand history shortcuts ``!!`` and ``!n``.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        if raw == "!!":
            if not self.command_history:
                raise InputError("No previous command in history.")
            return self.command_history[-1]
        if raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.command_history):
                raise InputError(f"History entry {index} does not exist.")
            return self.command_history[index - 1]
        return raw

    def record(self, raw):
        """Add a non-empty command to the history (bounded by MAX_HISTORY)."""
        if not raw:
            return
        self.command_history.append(raw)
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[:len(self.command_history) - MAX_HISTORY]

    @staticmethod
    def parse(raw):
        """Split a raw line into ``(command, args)``.

        Commas are treated as separators, so ``1,2,3,4`` equals ``1 2 3 4``.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = raw.replace(",", " ").split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        command = SHORTCUTS.get(word, word)
        if command not in COMMANDS:
            raise InputError(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens, count=4):
        """Validate and convert coordinate tokens to integers in ``[0, 800]``.

        Raises:
            InputError: On wrong count, non-integer token or out-of-range value.
        """
        if len(tokens) != count:
            raise InputError(f"Expected {count} integer coordinates, got {len(tokens)}.")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer.") from None
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"Coordinate {value} is out of range 0-{MAP_SIZE}.")
            values.append(value)
        return values

    @staticmethod
    def parse_count(tokens, default=1, maximum=1000):
        """Parse an optional positive repeat count argument.

        Raises:
            InputError: If the value is not a positive integer within range.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer.") from None
        if not 1 <= value <= maximum:
            raise InputError(f"Count must be between 1 and {maximum}.")
        return value

    def prompt_coordinates(self):
        """Prompt for the four order coordinates and return them validated."""
        raw = self.read_command(
            "Enter restaurant_x restaurant_y customer_x customer_y (0-800): ")
        tokens = raw.replace(",", " ").split()
        return self.parse_coordinates(tokens)
