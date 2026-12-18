"""Command parsing, coordinate validation and input history."""

import logging

from path_planner import validate_coordinate

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

COORDINATE_LABELS = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


class InputManager:
    """Reads commands, supports history shortcuts and validates input."""

    def __init__(self, input_func=input, output_func=print) -> None:
        """Create the input manager.

        Args:
            input_func: Callable used to read a line (injectable for tests).
            output_func: Callable used to print messages.
        """
        self.input_func = input_func
        self.output_func = output_func
        self.history = []

    def read_command(self, prompt: str = "> ") -> str:
        """Read one command line and apply history shortcuts.

        Supported shortcuts: ``!!`` repeats the last command and ``!n``
        repeats the n-th command from ``history``.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            The command text (may be empty).

        Raises:
            EOFError: When input is closed.
            ValueError: When a history shortcut cannot be resolved.
        """
        line = self.input_func(prompt).strip()
        if line == "!!":
            if not self.history:
                raise ValueError("no previous command to repeat")
            line = self.history[-1]
            self.output_func(f"Repeating: {line}")
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"no command #{index} in history")
            line = self.history[index - 1]
            self.output_func(f"Repeating: {line}")
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def parse_command(line: str):
        """Split a command line into a canonical command and arguments.

        Args:
            line: Raw command text.

        Returns:
            Tuple ``(command, args)``; command is lowercase and may be empty.
        """
        parts = line.split()
        if not parts:
            return "", []
        command = parts[0].lower()
        return COMMAND_ALIASES.get(command, command), parts[1:]

    @staticmethod
    def parse_coordinates(tokens) -> list:
        """Validate exactly four integer coordinates.

        Args:
            tokens: Sequence of four string or int tokens.

        Returns:
            List ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integer coordinates "
                "(restaurant_x restaurant_y customer_x customer_y), "
                f"got {len(tokens)} value(s)"
            )
        values = []
        for label, token in zip(COORDINATE_LABELS, tokens):
            try:
                number = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"{label} must be an integer, got '{token}'") from None
            try:
                values.append(validate_coordinate(number))
            except ValueError as exc:
                raise ValueError(f"{label}: {exc}") from None
        return values
