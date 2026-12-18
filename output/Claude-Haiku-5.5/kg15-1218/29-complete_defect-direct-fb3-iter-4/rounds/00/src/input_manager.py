"""Command parsing, input validation and command history."""

from grid import validate_coordinate

COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")

ALIASES = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
}
KNOWN_COMMANDS = frozenset({
    "start", "status", "orders", "riders", "map", "tick", "save",
    "history", "help", "quit", "exit",
})
MAX_HISTORY = 200


class InputManager:
    """Parses user input lines and validates coordinates.

    Attributes:
        history: List of previously executed command lines.
    """

    def __init__(self, prompt="dispatch> ", input_func=input):
        """Create the input manager.

        Args:
            prompt: Prompt string shown for each command.
            input_func: Function used to read a line (replaceable for tests).
        """
        self.prompt = prompt
        self.input_func = input_func
        self.history = []
        try:
            import readline  # noqa: F401 - enables line editing and arrow keys
        except ImportError:
            pass

    def read_line(self):
        """Read one command line from the user.

        Returns:
            The raw line with surrounding whitespace removed.
        """
        return self.input_func(self.prompt).strip()

    def expand(self, line):
        """Expand the ``!!`` shortcut into the previous command.

        Args:
            line: The raw input line.

        Returns:
            The expanded command line.

        Raises:
            ValueError: If ``!!`` is used with an empty history.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.history:
                raise ValueError("no previous command to repeat")
            return self.history[-1]
        return stripped

    def record(self, line):
        """Append an executed command to the history.

        Args:
            line: The command line.
        """
        if line:
            self.history.append(line)
            if len(self.history) > MAX_HISTORY:
                del self.history[:len(self.history) - MAX_HISTORY]

    def parse(self, line):
        """Split a command line into a command name and arguments.

        Args:
            line: The command line.

        Returns:
            Tuple ``(command, args)``; ``command`` is None for blank lines.

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return None, []
        word = tokens[0].lower()
        command = ALIASES.get(word, word)
        if command not in KNOWN_COMMANDS:
            raise ValueError(f"unknown command '{tokens[0]}'. "
                             "Type 'help' for the command list.")
        return command, tokens[1:]

    def parse_single(self, text, label):
        """Parse and validate one coordinate value.

        Args:
            text: Raw text entered by the user.
            label: Field name used in error messages.

        Returns:
            The validated integer.

        Raises:
            ValueError: If the text is not an integer or is out of range.
        """
        try:
            value = int(str(text).strip())
        except ValueError:
            raise ValueError(f"{label} must be an integer, got '{text}'")
        return validate_coordinate(value, label)

    def parse_coordinates(self, tokens):
        """Validate four coordinate tokens given on the command line.

        Args:
            tokens: List of four strings.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count is wrong or a value is invalid.
        """
        if len(tokens) != 4:
            raise ValueError("start needs 4 integers: restaurant x y "
                             f"and customer x y (got {len(tokens)})")
        return [self.parse_single(token, COORD_LABELS[index])
                for index, token in enumerate(tokens)]

    def read_coordinates(self, tokens):
        """Return order coordinates from arguments or interactive prompts.

        If ``tokens`` is empty the user is prompted for each value and
        invalid entries are re-requested. Typing ``cancel`` aborts.

        Args:
            tokens: Arguments that followed the ``start`` command.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the input is malformed or the user cancels.
        """
        if tokens:
            return self.parse_coordinates(tokens)
        values = []
        for label in COORD_LABELS:
            while True:
                raw = self.input_func(f"  {label} (0-800): ").strip()
                if raw.lower() in ("cancel", "q"):
                    raise ValueError("order input cancelled")
                try:
                    values.append(self.parse_single(raw, label))
                    break
                except ValueError as exc:
                    print(f"Invalid input: {exc}. Try again or type 'cancel'.")
        return values
