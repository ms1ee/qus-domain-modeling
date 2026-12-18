"""Command parsing, shortcuts, history and input validation."""

from order_model import MAP_SIZE

try:  # Optional line editing and history support.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    pass

COMMANDS = {
    "start", "status", "orders", "riders", "map", "tick",
    "history", "help", "save", "quit", "exit",
}

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

COORD_NAMES = ["restaurant_x", "restaurant_y", "customer_x", "customer_y"]


class CommandError(Exception):
    """Raised for invalid user input or commands."""


class InputManager:
    """Parse user commands and maintain command history."""

    def __init__(self, history_limit=200):
        """Create an input manager.

        Args:
            history_limit: Maximum number of remembered commands.
        """
        self.history = []
        self.history_limit = history_limit

    def read_line(self, prompt="> "):
        """Read one raw line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The entered line.

        Raises:
            EOFError: When input is closed.
        """
        return input(prompt)

    def expand(self, line):
        """Expand history references ``!!`` and ``!n``.

        Args:
            line: Raw user input.

        Returns:
            The stripped or expanded command line.

        Raises:
            CommandError: If the referenced history entry does not exist.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.history:
                raise CommandError("no previous command in history")
            return self.history[-1]
        if stripped.startswith("!") and stripped[1:].isdigit():
            index = int(stripped[1:])
            if index < 1 or index > len(self.history):
                raise CommandError(f"history entry {index} does not exist")
            return self.history[index - 1]
        return stripped

    def record(self, line):
        """Add a command to the history.

        Args:
            line: Command line to record.
        """
        if not line:
            return
        self.history.append(line)
        if len(self.history) > self.history_limit:
            del self.history[0]

    def parse(self, line):
        """Split a command line into a command name and arguments.

        Args:
            line: Command line text.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            CommandError: If the command is empty or unknown.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            raise CommandError("empty command")
        word = tokens[0].lower()
        command = SHORTCUTS.get(word, word)
        if command not in COMMANDS:
            raise CommandError(f"unknown command '{tokens[0]}'. Type 'help' for a list of commands.")
        return command, tokens[1:]

    @staticmethod
    def parse_int(token, name):
        """Parse an integer token.

        Args:
            token: Text to parse.
            name: Field name used in error messages.

        Returns:
            Parsed integer.

        Raises:
            CommandError: If the token is not an integer.
        """
        try:
            return int(token)
        except (TypeError, ValueError):
            raise CommandError(f"{name} must be an integer, got '{token}'") from None

    @classmethod
    def parse_coordinates(cls, tokens):
        """Parse and validate four order coordinates.

        Args:
            tokens: Sequence of four tokens.

        Returns:
            List of four integers in the range 0-800.

        Raises:
            CommandError: If the count, type or range is invalid.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise CommandError(
                "expected 4 coordinates: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token, name in zip(tokens, COORD_NAMES):
            value = cls.parse_int(token, name)
            if not 0 <= value <= MAP_SIZE:
                raise CommandError(f"{name} = {value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def prompt_coordinates(self, read=None):
        """Interactively prompt for four order coordinates.

        Args:
            read: Optional function used to read a line.

        Returns:
            List of four validated integers.
        """
        reader = read or self.read_line
        line = reader("Enter restaurant_x restaurant_y customer_x customer_y: ")
        return self.parse_coordinates(line.replace(",", " ").split())
