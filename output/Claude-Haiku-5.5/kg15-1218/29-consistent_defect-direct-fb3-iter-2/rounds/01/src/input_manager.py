"""Command parsing, shortcut resolution, history and input validation."""

from order import COORD_MAX, COORD_MIN

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
}


class InputManager:
    """Parses user input lines and keeps command history.

    Attributes:
        history: List of previously entered command lines.
    """

    def __init__(self):
        """Create an input manager with empty history."""
        self.history = []

    def record(self, line):
        """Store a successfully executed command line in history."""
        text = line.strip()
        if text:
            self.history.append(text)
            if len(self.history) > 200:
                del self.history[:len(self.history) - 200]

    def resolve(self, line):
        """Split a raw input line into a canonical command and arguments.

        Supports shortcut aliases (e.g. ``s`` for ``start``) and ``!!`` to
        repeat the previous command.

        Args:
            line: Raw input text.

        Returns:
            Tuple ``(command, args)``; command is an empty string for blank
            input.

        Raises:
            ValueError: If ``!!`` is used with empty history.
        """
        text = line.strip()
        if text == "!!":
            if not self.history:
                raise ValueError("no previous command to repeat")
            text = self.history[-1]
        if not text:
            return "", []
        parts = text.split()
        command = parts[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, parts[1:]

    @staticmethod
    def parse_integer(token, name="value"):
        """Convert a token to an integer with a helpful error message.

        Raises:
            ValueError: If the token is not an integer.
        """
        try:
            return int(token)
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be an integer, got '{token}'")

    @staticmethod
    def parse_coordinates(tokens):
        """Parse exactly four coordinate tokens.

        Args:
            tokens: Sequence of four strings.

        Returns:
            List of four integers in the range 0-800.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        values = [InputManager.parse_integer(t, "coordinate") for t in tokens]
        for value in values:
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"coordinate {value} out of range "
                    f"{COORD_MIN}-{COORD_MAX}")
        return values

    @staticmethod
    def prompt_coordinates(input_func=input):
        """Interactively prompt for four coordinates until valid.

        Entering ``cancel`` aborts the order input.

        Args:
            input_func: Callable used to read a line (injectable for tests).

        Returns:
            List of four integers, or None if the user cancelled.
        """
        prompts = [
            "Restaurant X (0-800): ",
            "Restaurant Y (0-800): ",
            "Customer X (0-800): ",
            "Customer Y (0-800): ",
        ]
        values = []
        for prompt in prompts:
            while True:
                try:
                    text = input_func(prompt).strip()
                except EOFError:
                    return None
                if text.lower() == "cancel":
                    return None
                try:
                    value = InputManager.parse_coordinates([text])[0]
                except ValueError as exc:
                    print(f"Invalid input: {exc}. Try again or type 'cancel'.")
                    continue
                values.append(value)
                break
        return values
