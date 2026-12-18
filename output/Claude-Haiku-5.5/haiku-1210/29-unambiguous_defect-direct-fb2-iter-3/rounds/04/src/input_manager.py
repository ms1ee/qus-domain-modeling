"""Command parsing, coordinate validation, prompts and command history."""

import config

try:  # readline gives arrow-key history on platforms that provide it
    import readline  # noqa: F401  pylint: disable=unused-import
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

COMMAND_ALIASES = {
    "s": "start", "start": "start",
    "st": "status", "status": "status",
    "o": "orders", "orders": "orders",
    "r": "riders", "riders": "riders",
    "m": "map", "map": "map",
    "t": "tick", "tick": "tick",
    "history": "history",
    "h": "help", "help": "help", "?": "help",
    "q": "quit", "quit": "quit", "exit": "quit", "x": "quit",
}

HISTORY_LIMIT = 100


class InputManager:
    """Reads user input, parses commands and validates coordinates."""

    def __init__(self, input_func=input):
        """Create the input manager.

        Args:
            input_func: Callable used to read a line (injectable for testing).
        """
        self.input_func = input_func
        self.history = []

    def read_line(self, prompt):
        """Read one line from the user, stripped, and record it in history.

        Args:
            prompt: Prompt string.

        Returns:
            The stripped input line (may be empty).

        Raises:
            EOFError: If input is closed.
        """
        line = self.input_func(prompt).strip()
        if line:
            self.history.append(line)
            if len(self.history) > HISTORY_LIMIT:
                del self.history[0]
        return line

    def last_command(self):
        """Return the most recent command line, or None."""
        return self.history[-1] if self.history else None

    def history_lines(self):
        """Return the numbered command history as a list of strings."""
        return [f"{i:>3}  {line}" for i, line in enumerate(self.history, start=1)]

    @staticmethod
    def parse_command(line):
        """Split a raw line into a canonical command name and argument tokens.

        Args:
            line: Raw input line.

        Returns:
            Tuple (command, args). ``command`` is None for an empty line and the
            raw lower-case word for unknown commands.
        """
        tokens = line.split()
        if not tokens:
            return None, []
        word = tokens[0].lower()
        return COMMAND_ALIASES.get(word, word), tokens[1:]

    @staticmethod
    def validate_coordinate(value):
        """Validate a single coordinate.

        Args:
            value: Integer value.

        Returns:
            The value unchanged.

        Raises:
            ValueError: If out of range.
        """
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise ValueError(f"coordinate {value} is outside the range "
                             f"{config.COORD_MIN}-{config.COORD_MAX}")
        return value

    @classmethod
    def parse_coordinates(cls, tokens):
        """Parse exactly four integer tokens into coordinates.

        Args:
            tokens: Sequence of strings [rx, ry, cx, cy].

        Returns:
            List of four integers.

        Raises:
            ValueError: On wrong count, non-integer token or out-of-range value.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                             f"customer_x customer_y (got {len(tokens)})")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"'{token}' is not an integer") from exc
            values.append(cls.validate_coordinate(value))
        return values

    def prompt_coordinates(self):
        """Interactively ask for four coordinates until valid or cancelled.

        Returns:
            List of four integers, or None if the user cancels.

        Raises:
            EOFError: If input is closed.
        """
        print("Enter: restaurant_x restaurant_y customer_x customer_y "
              "(0-800, or 'cancel').")
        while True:
            line = self.read_line("  order> ")
            if line.lower() in ("cancel", "c", ""):
                return None
            try:
                return self.parse_coordinates(line.split())
            except ValueError as exc:
                print(f"  Invalid input: {exc}. Please try again.")
