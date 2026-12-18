"""Command parsing, shortcut expansion, history and coordinate validation."""

import logging

logger = logging.getLogger("dispatch.input")

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "n": "step",
    "c": "check",
    "w": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
    "hist": "history",
}

COMMANDS = {
    "start", "status", "orders", "riders", "map", "step", "check",
    "save", "history", "help", "quit", "exit",
}

COORDINATE_LABELS = (
    "restaurant x",
    "restaurant y",
    "customer x",
    "customer y",
)


class InputManager:
    """Reads and validates user commands.

    Attributes:
        command_history: Chronological list of entered commands.
    """

    MIN_COORD = 0
    MAX_COORD = 1000

    def __init__(self):
        """Create an input manager with an empty history."""
        self.command_history = []

    def read_command(self, input_func=input, prompt="dispatch> "):
        """Read one line, expanding the '!!' repeat-last shortcut.

        Args:
            input_func: Callable used to read a line (defaults to ``input``).
            prompt: Prompt string shown to the user.

        Returns:
            The stripped command line (may be an empty string).

        Raises:
            ValueError: If '!!' is used with an empty history.
        """
        raw = input_func(prompt).strip()
        if raw == "!!":
            if not self.command_history:
                raise ValueError("no previous command in history")
            raw = self.command_history[-1]
        if raw:
            self.command_history.append(raw)
        return raw

    def parse(self, line):
        """Split a command line into a canonical command and arguments.

        Args:
            line: The raw command line.

        Returns:
            A tuple ``(command, args)``; ``command`` is '' for empty input.

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        command = SHORTCUTS.get(name, name)
        if command not in COMMANDS:
            raise ValueError(f"unknown command '{tokens[0]}'. "
                             "Type 'help' for the command list.")
        return command, tokens[1:]

    @classmethod
    def parse_coordinates(cls, tokens):
        """Validate four coordinate tokens and convert them to integers.

        Args:
            tokens: Sequence of four strings or ints.

        Returns:
            A list of four integers ``[rx, ry, cx, cy]``.

        Raises:
            ValueError: On wrong count, non-integer input or out-of-range
                values (valid range 0-1000).
        """
        if len(tokens) != 4:
            raise ValueError("expected exactly 4 coordinates: "
                             "restaurant_x restaurant_y customer_x customer_y")
        values = []
        for label, token in zip(COORDINATE_LABELS, tokens):
            try:
                value = int(str(token).strip())
            except ValueError:
                raise ValueError(
                    f"{label} must be an integer, got '{token}'") from None
            if not cls.MIN_COORD <= value <= cls.MAX_COORD:
                raise ValueError(
                    f"{label} {value} out of range "
                    f"({cls.MIN_COORD}-{cls.MAX_COORD})")
            values.append(value)
        return values

    @classmethod
    def prompt_coordinates(cls, input_func=input):
        """Interactively ask for the four coordinates.

        Args:
            input_func: Callable used to read a line.

        Returns:
            The raw string tokens entered by the user.
        """
        tokens = []
        for label in COORDINATE_LABELS:
            tokens.append(input_func(f"  {label} (0-1000): ").strip())
        return tokens
