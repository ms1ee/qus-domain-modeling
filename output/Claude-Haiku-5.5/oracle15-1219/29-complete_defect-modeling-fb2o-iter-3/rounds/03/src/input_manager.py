"""Command parsing, shortcut handling and validated input collection."""

from path_planner import MAP_SIZE

COMMAND_ALIASES = {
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
    "exit": "quit",
}
KNOWN_COMMANDS = {
    "start", "status", "orders", "riders", "map",
    "tick", "history", "help", "quit",
}


def _parse_int(token):
    """Convert a token to an int, raising a friendly error otherwise."""
    try:
        return int(str(token).strip())
    except ValueError as exc:
        raise ValueError(f"'{token}' is not an integer") from exc


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        reader: Callable used to read a line (default ``input``).
        writer: Callable used to print messages (default ``print``).
        command_history: List of previously accepted command strings.
    """

    def __init__(self, reader=input, writer=print):
        """Create the input manager.

        Args:
            reader: Callable accepting a prompt and returning a string.
            writer: Callable used for messages.
        """
        self.reader = reader
        self.writer = writer
        self.command_history = []

    def read_line(self, prompt="> "):
        """Read one raw line from the user.

        Args:
            prompt: Prompt string.

        Returns:
            The entered line without surrounding whitespace.

        Raises:
            EOFError: If the input stream is closed.
        """
        return self.reader(prompt).strip()

    def parse_command(self, line):
        """Parse a command line into a canonical name and arguments.

        Supports aliases (for example ``s`` for ``start``), and ``!!``
        to repeat the previous command.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command_name, argument_list)``.

        Raises:
            ValueError: If the line is empty, the command is unknown, or
                there is no previous command for ``!!``.
        """
        text = line.strip()
        if not text:
            raise ValueError("empty command")
        if text == "!!":
            if not self.command_history:
                raise ValueError("no previous command to repeat")
            text = self.command_history[-1]
        tokens = text.split()
        raw_name = tokens[0].lower()
        name = COMMAND_ALIASES.get(raw_name, raw_name)
        if name not in KNOWN_COMMANDS:
            raise ValueError(f"unknown command '{tokens[0]}'. Type 'help'.")
        self.command_history.append(text)
        return name, tokens[1:]

    def validate_coordinate(self, value):
        """Ensure a coordinate lies within 0-800.

        Args:
            value: Integer coordinate.

        Returns:
            The validated integer.

        Raises:
            ValueError: If out of range.
        """
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(
                f"coordinate {value} is out of range (0-{MAP_SIZE})")
        return value

    def parse_coordinates(self, tokens):
        """Parse and validate four integer coordinates.

        Args:
            tokens: Sequence of four strings:
                restaurant_x, restaurant_y, customer_x, customer_y.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        return [self.validate_coordinate(_parse_int(t)) for t in tokens]

    def prompt_coordinates(self):
        """Interactively ask for the four coordinates, re-prompting on error.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If input ends before all values are provided.
        """
        labels = ("restaurant x", "restaurant y", "customer x", "customer y")
        values = []
        for label in labels:
            while True:
                try:
                    raw = self.read_line(f"Enter {label} (0-{MAP_SIZE}): ")
                except EOFError as exc:
                    raise ValueError("input cancelled") from exc
                if raw.lower() in ("quit", "exit"):
                    raise ValueError("order input cancelled")
                try:
                    values.append(self.validate_coordinate(_parse_int(raw)))
                    break
                except ValueError as exc:
                    self.writer(f"Invalid {label}: {exc}. Please try again.")
        return values
