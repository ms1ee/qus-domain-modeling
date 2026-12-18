"""Command parsing, shortcut resolution, history and input validation."""

from grid import validate_coordinate

try:  # Optional: enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

COMMAND_ALIASES = {
    "a": "start",
    "order": "start",
    "s": "status",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "n": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "exit": "quit",
    "x": "quit",
    "hist": "history",
    "w": "save",
}

MAX_HISTORY = 200


class InputManager:
    """Reads lines from the user, resolves commands and validates arguments.

    Attributes:
        history: Previously entered command lines (most recent last).
    """

    def __init__(self):
        """Create an empty command history."""
        self.history = []

    def read_line(self, prompt="dispatch> "):
        """Read one line from standard input and record it in the history.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            The raw input line without the trailing newline.

        Raises:
            EOFError, KeyboardInterrupt: Propagated to the caller.
        """
        line = input(prompt)
        if line.strip():
            self.history.append(line)
            if len(self.history) > MAX_HISTORY:
                self.history = self.history[-MAX_HISTORY:]
            if readline is not None:
                readline.add_history(line)
        return line

    @staticmethod
    def parse(line):
        """Split a line into a canonical command name and its arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command, args)``. ``command`` is None for empty input.
        """
        tokens = line.strip().split()
        if not tokens:
            return None, []
        word = tokens[0].lower()
        command = COMMAND_ALIASES.get(word, word)
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer tokens as restaurant and customer coordinates.

        Args:
            tokens: Sequence of four string or integer tokens.

        Returns:
            Tuple ``((restaurant_x, restaurant_y), (customer_x, customer_y))``.

        Raises:
            ValueError: With a descriptive message on any validation failure.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant_x restaurant_y "
                f"customer_x customer_y) but got {len(tokens)}"
            )
        labels = ("restaurant x", "restaurant y", "customer x", "customer y")
        values = []
        for label, token in zip(labels, tokens):
            try:
                number = int(token)
            except (TypeError, ValueError):
                raise ValueError(
                    f"{label} must be an integer, got {token!r}"
                ) from None
            values.append(validate_coordinate(number, label))
        return (values[0], values[1]), (values[2], values[3])
