"""Command parsing, shortcut keys, command history and input validation."""

from path_planner import MAP_SIZE

COMMANDS = {
    "start", "status", "orders", "riders", "map", "tick",
    "history", "help", "save", "load", "quit", "exit",
}
ALIASES = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
}


class CommandError(Exception):
    """Raised when user input cannot be parsed or validated."""


class InputManager:
    """Reads and validates user commands and coordinate input."""

    def __init__(self, reader=None, output=print, history_limit=100):
        """Create the input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
            output: Callable used to print messages.
            history_limit: Maximum number of remembered commands.
        """
        self._reader = reader or input
        self._output = output
        self._history_limit = history_limit
        self.history = []
        try:
            import readline as _readline  # enables arrow-key recall when present
        except ImportError:
            _readline = None
        self._readline = _readline

    def read_line(self, prompt):
        """Read one raw line and remember it in the command history.

        Raises:
            EOFError: When the input stream is closed.
        """
        line = self._reader(prompt)
        if line.strip():
            self.history.append(line.strip())
            if len(self.history) > self._history_limit:
                del self.history[0]
        return line

    def parse(self, line):
        """Parse a command line into (command, arguments).

        Returns:
            Tuple (command, args). An empty line yields ("", []), which the
            caller treats as a bare tick.

        Raises:
            CommandError: If the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        command = ALIASES.get(word, word)
        if command not in COMMANDS:
            raise CommandError(f"unknown command '{tokens[0]}'. Type 'help' for the list.")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer tokens: restaurant x/y and customer x/y.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List of four integers.

        Raises:
            CommandError: If the count, type or range is invalid.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise CommandError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise CommandError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise CommandError(f"coordinate {value} is outside 0-{MAP_SIZE}")
            values.append(value)
        return values

    def read_coordinates(self, prompt):
        """Prompt until four valid coordinates are entered or the user cancels.

        Returns:
            List of four integers, or None when cancelled ('c' or empty line).

        Raises:
            EOFError: When the input stream is closed.
        """
        while True:
            line = self.read_line(prompt)
            if line.strip().lower() in ("", "c", "cancel"):
                return None
            try:
                return self.parse_coordinates(line.split())
            except CommandError as exc:
                self._output(f"Invalid input: {exc}. Try again or 'c' to cancel.")
