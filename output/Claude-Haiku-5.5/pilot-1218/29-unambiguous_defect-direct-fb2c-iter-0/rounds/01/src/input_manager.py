"""Command parsing, coordinate validation and command history."""

from pathplanner import MAP_SIZE

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "exit": "quit",
}
COORD_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


class InputError(Exception):
    """Raised for invalid user input."""


class InputManager:
    """Reads, parses and validates user commands."""

    def __init__(self, use_readline=True):
        """Create the input manager and optionally enable line editing.

        Args:
            use_readline: If True and available, import readline to enable
                arrow-key history and line editing.
        """
        self.history = []
        if use_readline:
            try:
                import readline  # noqa: F401  pylint: disable=unused-import
            except ImportError:
                pass

    def read_command(self, prompt):
        """Read one raw line from the user and record it in history.

        Args:
            prompt: Prompt string to display.

        Returns:
            The stripped input line (may be empty).
        """
        line = input(prompt).strip()
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def parse(line):
        """Split a command line into a normalised command name and arguments.

        Returns:
            Tuple (command, args). Command is empty for blank input.
        """
        parts = line.split()
        if not parts:
            return "", []
        command = parts[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, parts[1:]

    @staticmethod
    def parse_int(text, name):
        """Convert ``text`` to int, raising InputError with a helpful message."""
        try:
            return int(text)
        except ValueError:
            raise InputError(f"{name} must be an integer, got '{text}'") from None

    @classmethod
    def parse_coordinates(cls, tokens):
        """Validate four coordinate tokens.

        Args:
            tokens: Sequence of four strings: restaurant_x, restaurant_y,
                customer_x, customer_y.

        Returns:
            List of four integers in the range 0-800.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected 4 coordinates: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token, name in zip(tokens, COORD_NAMES):
            value = cls.parse_int(token, name)
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"{name}={value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Interactively ask for the four coordinates.

        Returns:
            List of four validated integers.
        """
        tokens = []
        for name in COORD_NAMES:
            tokens.append(input(f"  {name} (0-{MAP_SIZE}): ").strip())
        return self.parse_coordinates(tokens)
