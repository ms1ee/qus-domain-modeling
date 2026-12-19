"""Command parsing, validation and interactive input handling."""

import logging

from config import DEFAULT_CONFIG  # noqa: F401  (kept for config consistency)
from path_planner import MAP_SIZE

logger = logging.getLogger(__name__)

COMMANDS = {"start", "status", "orders", "riders", "map", "tick",
            "history", "help", "save", "quit"}
ALIASES = {
    "a": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "quit",
    "exit": "quit",
}
COORD_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]
DEFAULT_SAVE_PATH = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 1000


class InputError(ValueError):
    """Raised when user input cannot be parsed or validated."""


class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name.
        arguments: Integer arguments (e.g. coordinates or tick count).
        raw_args: Raw text of the command line (used for file paths).
    """

    def __init__(self, name, arguments=None, raw_args=""):
        """Create a command.

        Args:
            name: Canonical command name.
            arguments: List of integer arguments.
            raw_args: Original command text.
        """
        self.name = name
        self.arguments = list(arguments or [])
        self.raw_args = raw_args

    def __repr__(self):
        return f"Command(name={self.name!r}, arguments={self.arguments!r})"


class InputManager:
    """Reads, parses and validates commands; keeps command history."""

    def __init__(self):
        """Create the input manager and enable line editing when available."""
        self.history = []
        self._setup_readline()

    @staticmethod
    def _setup_readline():
        """Enable arrow-key history on platforms that provide readline."""
        try:
            import readline  # noqa: F401  pylint: disable=unused-import
        except ImportError:
            logger.debug("readline not available; history navigation disabled.")

    def read_command(self, prompt="dispatch> "):
        """Read one line from stdin and parse it.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            Command or None: The parsed command, or None for an empty line.

        Raises:
            InputError: If the line is invalid.
        """
        line = input(prompt)
        return self.parse(line)

    def parse(self, line):
        """Parse a raw command line.

        Args:
            line: Text entered by the user.

        Returns:
            Command or None: None for blank input.

        Raises:
            InputError: On unknown commands or invalid arguments.
        """
        text = (line or "").strip()
        if not text:
            return None
        if text == "!!":
            if not self.history:
                raise InputError("No previous command to repeat.")
            text = self.history[-1]
        self.history.append(text)

        tokens = text.split()
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        args = tokens[1:]
        if name not in COMMANDS:
            raise InputError(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")

        if name == "start":
            if not args:
                numbers = self.prompt_coordinates()
            elif len(args) == 4:
                numbers = self.parse_coordinates(args)
            else:
                raise InputError("start needs 4 integers: restaurant_x restaurant_y "
                                 "customer_x customer_y (or no arguments to be prompted).")
            return Command("start", numbers, text)

        if name == "tick":
            if not args:
                count = 1
            elif len(args) == 1:
                count = self._parse_int(args[0], "tick count")
            else:
                raise InputError("tick takes at most one argument.")
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise InputError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}.")
            return Command("tick", [count], text)

        if name == "save":
            return Command("save", [], " ".join(args) or DEFAULT_SAVE_PATH, )

        return Command(name, [], text)

    @staticmethod
    def _parse_int(token, label):
        """Convert ``token`` to int or raise InputError."""
        try:
            return int(token)
        except ValueError as exc:
            raise InputError(f"{label} must be an integer, got '{token}'.") from exc

    def parse_coordinates(self, tokens):
        """Validate four coordinate tokens.

        Args:
            tokens: Four strings representing integers.

        Returns:
            list[int]: Validated coordinates in the range 0..800.

        Raises:
            InputError: If any token is invalid.
        """
        values = []
        for label, token in zip(COORD_LABELS, tokens):
            number = self._parse_int(token, label)
            if not 0 <= number <= MAP_SIZE:
                raise InputError(f"{label} {number} is out of range 0-{MAP_SIZE}.")
            values.append(number)
        return values

    def prompt_coordinates(self):
        """Interactively ask for the four coordinates.

        Returns:
            list[int]: Validated coordinates.
        """
        values = []
        for label in COORD_LABELS:
            while True:
                raw = input(f"  {label} (0-{MAP_SIZE}): ")
                try:
                    values.extend(self.parse_coordinates([raw]))
                    break
                except InputError as exc:
                    print(f"  Error: {exc} Please try again.")
        return values
