"""Command parsing, shortcut resolution and input validation."""

from config import CONFIG

try:  # Optional: enables arrow-key editing and history on supported systems.
    import readline  # noqa: F401  pylint: disable=unused-import
except ImportError:  # pragma: no cover - Windows without readline
    readline = None


class InputError(ValueError):
    """Raised for invalid user input."""


COMMAND_ALIASES = {
    "start": "start",
    "s": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "step": "step",
    "save": "save",
    "history": "history",
    "h": "history",
    "help": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        history: Previously entered command lines (most recent last).
    """

    def __init__(self, history_limit=200):
        """Create the input manager.

        Args:
            history_limit: Maximum number of remembered command lines.
        """
        self.history = []
        self.history_limit = history_limit
        self.last = None
        if readline is not None:
            try:
                readline.set_history_length(history_limit)
            except (AttributeError, OSError):
                pass

    def read_line(self, prompt="dispatch> "):
        """Read one stripped line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped line. Raises ``EOFError`` on end of input.
        """
        return input(prompt).strip()

    def _remember(self, text):
        """Store a command line in the history."""
        self.last = text
        self.history.append(text)
        if len(self.history) > self.history_limit:
            del self.history[0]

    def parse(self, line):
        """Parse a command line into a canonical command and arguments.

        ``!!`` repeats the previous command.

        Args:
            line: Raw command text.

        Returns:
            Tuple ``(command, args)`` where ``args`` is a list of strings.

        Raises:
            InputError: If the line is empty or the command is unknown.
        """
        text = line.strip()
        if not text:
            raise InputError("empty command")
        if text == "!!":
            if not self.last:
                raise InputError("no previous command to repeat")
            text = self.last
        parts = text.split()
        name = parts[0].lower()
        command = COMMAND_ALIASES.get(name)
        if command is None:
            raise InputError(f"unknown command '{name}'. Type 'help'.")
        self._remember(text)
        return command, parts[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Parse and validate four integer coordinates.

        Args:
            tokens: Sequence of strings; commas or spaces may separate them.

        Returns:
            List of four integers.

        Raises:
            InputError: If the count, type or range is invalid.
        """
        parts = " ".join(tokens).replace(",", " ").split()
        if len(parts) != 4:
            raise InputError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        size = CONFIG["map_size"]
        values = []
        for token in parts:
            try:
                value = int(token)
            except ValueError as exc:
                raise InputError(f"'{token}' is not an integer") from exc
            if not 0 <= value <= size:
                raise InputError(
                    f"coordinate {value} is out of range 0-{size}")
            values.append(value)
        return values

    def read_coordinates(self):
        """Prompt until four valid coordinates are entered.

        Returns:
            List of four integers.

        Raises:
            InputError: If the user cancels with an empty line.
        """
        while True:
            line = self.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y "
                "(blank to cancel): ")
            if not line:
                raise InputError("order input cancelled")
            try:
                return self.parse_coordinates(line.split())
            except InputError as exc:
                print(f"Invalid input: {exc}. Please try again.")
