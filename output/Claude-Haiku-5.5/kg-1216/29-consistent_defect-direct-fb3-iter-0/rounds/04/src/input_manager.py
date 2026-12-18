"""Command parsing, shortcut handling, history and input validation."""

import logging

logger = logging.getLogger(__name__)

try:  # Enables line editing and history with arrow keys where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
            "save", "load", "history", "help", "quit", "exit")

SHORTCUTS = {
    "a": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "l": "load",
    "h": "help",
    "?": "help",
    "q": "quit",
}

COORD_MIN = 0
COORD_MAX = 1000


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads and validates user commands.

    Attributes:
        prompt (str): Prompt string shown before each command.
        history (list[str]): Raw command lines entered this session.
    """

    def __init__(self, prompt="dispatch> "):
        """Create an input manager.

        Args:
            prompt (str): Prompt text for command entry.
        """
        self.prompt = prompt
        self.history = []

    def read_command(self):
        """Read one command line from standard input.

        Supports ``!!`` to repeat the previous command and records every
        non-empty command in the history.

        Returns:
            tuple[str, list[str]] | None: ``(command, args)``, or ``None`` for
            an empty line.

        Raises:
            InputError: If the command is unknown or ``!!`` has no history.
            EOFError: If standard input is closed.
        """
        raw = input(self.prompt).strip()
        if not raw:
            return None
        if raw == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            raw = self.history[-1]
        self.history.append(raw)
        return self.parse_command(raw)

    @staticmethod
    def parse_command(line):
        """Split a command line into a canonical command name and arguments.

        Args:
            line (str): Raw input line.

        Returns:
            tuple[str, list[str]]: Command name and argument tokens.

        Raises:
            InputError: If the command is not recognised.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("empty command")
        name = tokens[0].lower()
        name = SHORTCUTS.get(name, name)
        if name not in COMMANDS:
            raise InputError(f"unknown command '{tokens[0]}'. "
                             f"Type 'help' for the command list.")
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer tokens: restaurant x/y and customer x/y.

        Args:
            tokens (list[str]): Raw coordinate tokens.

        Returns:
            list[int]: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: On wrong token count, non-integer or out-of-range
            values.
        """
        if len(tokens) != 4:
            raise InputError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise InputError(f"'{token}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(f"coordinate {value} is outside the range "
                                 f"{COORD_MIN}-{COORD_MAX}")
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Interactively ask for the four order coordinates.

        Returns:
            list[int]: Validated coordinates.

        Raises:
            InputError: If the entered values are invalid.
        """
        text = input("Enter restaurant_x restaurant_y customer_x customer_y: ")
        return self.parse_coordinates(text.split())
