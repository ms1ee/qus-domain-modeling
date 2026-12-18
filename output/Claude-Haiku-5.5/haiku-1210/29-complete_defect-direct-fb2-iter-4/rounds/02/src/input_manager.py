"""Command parsing, shortcuts, history and input validation."""

import config

try:  # Optional line editing and history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

COMMANDS = {
    "help", "start", "status", "orders", "riders",
    "map", "tick", "run", "save", "quit",
}
ALIASES = {
    "h": "help",
    "?": "help",
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "exit": "quit",
    "q": "quit",
    "x": "quit",
}
COORD_LABELS = (
    "restaurant_x", "restaurant_y", "customer_x", "customer_y",
)


class InputManager:
    """Read, parse and validate user commands."""

    def __init__(self, input_func=input, output=print):
        """Create an input manager.

        Args:
            input_func: Callable used to read a line (injectable for tests).
            output: Callable used to print messages.
        """
        self._input = input_func
        self._output = output
        self.history = []

    def read_line(self, prompt):
        """Read one line from the user.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped input string.
        """
        return self._input(prompt).strip()

    def record(self, line):
        """Add a command to the history (and readline history if present)."""
        self.history.append(line)
        if readline is not None:
            try:
                readline.add_history(line)
            except (AttributeError, OSError):  # pragma: no cover
                pass

    def parse_command(self, line):
        """Parse a raw input line into ``(command, arguments)``.

        Supports aliases (e.g. ``s``), ``!!`` to repeat the last command,
        and returns ``("", [])`` for blank input.

        Args:
            line: Raw input line.

        Returns:
            Tuple of canonical command name and list of argument tokens.
        """
        text = line.strip()
        if not text:
            return "", []
        if text == "!!":
            if not self.history:
                return "", []
            text = self.history[-1]
        self.record(text)
        tokens = text.split()
        word = tokens[0].lower()
        name = ALIASES.get(word, word)
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer tokens as restaurant and customer coords.

        Args:
            tokens: List of four strings.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: With a descriptive message on any problem.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values = []
        for label, token in zip(COORD_LABELS, tokens):
            try:
                number = int(token)
            except ValueError:
                raise ValueError(f"{label} '{token}' is not an integer") from None
            values.append(config.validate_coordinate(number, label))
        return values

    def read_coordinates(self, tokens=None):
        """Obtain four validated coordinates from tokens or the user.

        Re-prompts after invalid input. A blank line cancels.

        Args:
            tokens: Optional tokens already supplied with the command.

        Returns:
            List of four integers, or None if the user cancelled.
        """
        pending = list(tokens) if tokens else None
        while True:
            if pending is None:
                line = self.read_line(
                    "Enter restaurant_x restaurant_y customer_x customer_y "
                    "(blank to cancel): "
                )
                if not line:
                    return None
                pending = line.split()
            try:
                return self.parse_coordinates(pending)
            except ValueError as exc:
                self._output(f"Invalid input: {exc}. Please try again.")
                pending = None
