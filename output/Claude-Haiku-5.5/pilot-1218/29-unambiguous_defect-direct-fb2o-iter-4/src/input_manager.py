"""Command parsing, coordinate validation and command history."""

try:
    import readline  # noqa: F401  (enables arrow-key history where available)
except ImportError:  # pragma: no cover - platform dependent
    readline = None

MIN_COORD = 0
MAX_COORD = 800

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "w": "wait",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
}

COMMANDS = ("start", "status", "orders", "riders", "map",
            "wait", "history", "help", "quit", "exit")


class InputManager:
    """Reads and validates user commands.

    Args:
        max_history (int): Maximum number of remembered commands.
    """

    def __init__(self, max_history=100):
        """Initialize an empty history.

        Args:
            max_history (int): Maximum history length.
        """
        self.history = []
        self.max_history = max_history

    def read_line(self, prompt):
        """Read one line from standard input.

        ``!!`` repeats the previous command.

        Args:
            prompt (str): Prompt text.

        Returns:
            str | None: Stripped line, or None at end of input.
        """
        try:
            line = input(prompt)
        except EOFError:
            return None
        except KeyboardInterrupt:
            print()
            return "quit"
        line = line.strip()
        if line == "!!":
            if not self.history:
                print("No previous command.")
                return ""
            line = self.history[-1]
            print("Repeating: " + line)
        if line:
            self._record(line)
        return line

    def _record(self, line):
        """Store a command in the history.

        Args:
            line (str): Command line.
        """
        self.history.append(line)
        if len(self.history) > self.max_history:
            self.history.pop(0)

    @staticmethod
    def parse_command(line):
        """Split a command line into a normalized command and arguments.

        Args:
            line (str): Raw command line.

        Returns:
            tuple[str, list[str]]: Command name (lowercase, aliases resolved)
            and argument tokens.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        return ALIASES.get(word, word), tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four coordinate tokens.

        Args:
            tokens (list[str]): ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            list[int]: Parsed integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError("'%s' is not an integer" % token)
            if not MIN_COORD <= value <= MAX_COORD:
                raise ValueError("coordinate %d is out of range %d-%d"
                                 % (value, MIN_COORD, MAX_COORD))
            values.append(value)
        return values

    @staticmethod
    def parse_positive_int(tokens, default=1, maximum=1000):
        """Parse an optional positive integer argument.

        Args:
            tokens (list[str]): Argument tokens.
            default (int): Value when no argument is given.
            maximum (int): Upper bound.

        Returns:
            int: Parsed value.

        Raises:
            ValueError: If the value is not a positive integer within bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise ValueError("'%s' is not an integer" % tokens[0])
        if not 1 <= value <= maximum:
            raise ValueError("value must be between 1 and %d" % maximum)
        return value

    def history_lines(self):
        """Return the command history as numbered text lines.

        Returns:
            list[str]: Numbered history entries.
        """
        return ["%3d  %s" % (i + 1, line) for i, line in enumerate(self.history)]
