"""Command parsing, shortcut resolution, history and input validation."""

import re

import config

try:  # readline is optional and unavailable on some platforms
    import readline  # noqa: F401  pylint: disable=unused-import
except ImportError:  # pragma: no cover
    readline = None

COMMAND_ALIASES = {
    "start": "start",
    "s": "start",
    "order": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "save": "save",
    "history": "history",
    "!!": "repeat",
    "help": "help",
    "h": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}

COORDINATE_LABELS = [
    "Restaurant X",
    "Restaurant Y",
    "Customer X",
    "Customer Y",
]


class InputManager:
    """Parses user commands and validates coordinate input.

    Attributes:
        history: List of successfully executed command lines.
    """

    def __init__(self, history_size=100):
        """Create the input manager and configure readline history if present.

        Args:
            history_size: Maximum number of readline history entries.
        """
        self.history = []
        self._history_size = history_size
        if readline is not None:
            try:
                readline.set_history_length(history_size)
            except (AttributeError, OSError):
                pass

    def record(self, line):
        """Add an executed command to the history.

        Args:
            line: The command text.
        """
        self.history.append(line)
        if len(self.history) > self._history_size:
            del self.history[0]
        if readline is not None:
            try:
                readline.add_history(line)
            except (AttributeError, OSError):
                pass

    def parse_command(self, line):
        """Split a command line into a canonical command and its arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command, rest, error)``. ``command`` is None for blank
            input; ``error`` is a message when the command is unknown.
        """
        text = (line or "").strip()
        if not text:
            return None, "", None
        keyword, _, rest = text.partition(" ")
        keyword = keyword.lower()
        command = COMMAND_ALIASES.get(keyword)
        if command is None:
            return None, "", f"Unknown command '{keyword}'. Type 'help' for the command list."
        return command, rest.strip(), None

    @staticmethod
    def parse_coordinate_value(text, label):
        """Parse and range-check a single integer coordinate.

        Args:
            text: Raw text entered by the user.
            label: Name of the coordinate, used in error messages.

        Returns:
            The integer value.

        Raises:
            ValueError: If the text is not an integer or is out of range.
        """
        try:
            value = int(text)
        except ValueError:
            raise ValueError(f"{label} must be an integer, got '{text}'.") from None
        size = config.SETTINGS["map_size"]
        if not 0 <= value <= size:
            raise ValueError(f"{label} must be between 0 and {size}, got {value}.")
        return value

    def parse_coordinate_list(self, text):
        """Parse four integers separated by whitespace or commas.

        Args:
            text: Input text such as ``"10 20 300 400"``.

        Returns:
            List of four integers ``[rx, ry, cx, cy]``.

        Raises:
            ValueError: If the count or any value is invalid.
        """
        tokens = [t for t in re.split(r"[\s,]+", text.strip()) if t]
        if len(tokens) != 4:
            raise ValueError(f"Expected 4 integers (restaurant x y, customer x y), got {len(tokens)}.")
        return [self.parse_coordinate_value(tok, label)
                for tok, label in zip(tokens, COORDINATE_LABELS)]

    def prompt_coordinates(self, input_func=input, output=print):
        """Interactively prompt for the four order coordinates.

        Invalid entries are reported and re-requested. A blank entry cancels.

        Args:
            input_func: Callable used to read a line of input.
            output: Callable used to print messages.

        Returns:
            List ``[rx, ry, cx, cy]`` or None if cancelled.
        """
        output("Enter order coordinates (0-800). Leave a field blank to cancel.")
        values = []
        for label in COORDINATE_LABELS:
            while True:
                try:
                    text = input_func(f"  {label}: ").strip()
                except EOFError:
                    return None
                if not text:
                    return None
                try:
                    values.append(self.parse_coordinate_value(text, label))
                    break
                except ValueError as exc:
                    output(f"  Invalid input: {exc}")
        return values
