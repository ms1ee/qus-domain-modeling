"""Command parsing, shortcut handling, history and input validation."""

import logging

logger = logging.getLogger(__name__)

MIN_COORD = 0
MAX_COORD = 800
MAX_TICKS_PER_COMMAND = 1000
DEFAULT_SAVE_PATH = "dispatch_state.json"


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads and validates user commands from a text source.

    Attributes:
        COMMANDS: Full command names.
        SHORTCUTS: Mapping from short keys to full command names.
        history: Previously entered command lines.
    """

    COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
                "save", "help", "quit", "exit")
    SHORTCUTS = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "w": "save",
        "h": "help",
        "?": "help",
        "q": "quit",
    }

    def __init__(self, reader=input):
        """Create an input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader
        self.history = []
        self._enable_readline()

    @staticmethod
    def _enable_readline():
        """Enable line editing and arrow-key history when available."""
        try:
            import readline  # noqa: F401
        except ImportError:
            logger.debug("readline not available; history editing disabled")

    def read_line(self, prompt="> "):
        """Read one line, expanding ``!!`` to the previous command.

        Args:
            prompt: Prompt text.

        Returns:
            str: Stripped command line (may be empty).

        Raises:
            InputError: If ``!!`` is used with no history.
        """
        line = self._reader(prompt).strip()
        if line == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            line = self.history[-1]
        if line:
            self.history.append(line)
        return line

    def parse_command(self, line):
        """Split a command line into a canonical name and arguments.

        Args:
            line: Raw command text.

        Returns:
            tuple[str, list[str]]: Command name and argument tokens.

        Raises:
            InputError: If the command is empty or unknown.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("empty command")
        raw = tokens[0].lower()
        name = self.SHORTCUTS.get(raw, raw)
        if name not in self.COMMANDS:
            raise InputError(f"unknown command '{tokens[0]}'. "
                             "Type 'help' for the command list")
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of four strings.

        Returns:
            list[int]: Validated coordinates.

        Raises:
            InputError: On wrong count, non-integer or out-of-range value.
        """
        if len(tokens) != 4:
            raise InputError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not MIN_COORD <= value <= MAX_COORD:
                raise InputError(f"coordinate {value} is outside the range "
                                 f"{MIN_COORD}-{MAX_COORD}")
            values.append(value)
        return values

    def read_order_coordinates(self, args):
        """Obtain order coordinates from arguments or an interactive prompt.

        Args:
            args: Tokens given after the ``start`` command.

        Returns:
            list[int]: Four validated coordinates.
        """
        if args:
            return self.parse_coordinates(args)
        line = self.read_line("Enter restaurant_x restaurant_y "
                              "customer_x customer_y: ")
        return self.parse_coordinates(line.split())

    @staticmethod
    def parse_tick_count(args):
        """Parse the optional tick count of the ``tick`` command.

        Args:
            args: Argument tokens.

        Returns:
            int: Number of ticks (1 by default).

        Raises:
            InputError: If the value is not a positive integer within limits.
        """
        if not args:
            return 1
        try:
            count = int(args[0])
        except ValueError:
            raise InputError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise InputError(f"tick count must be 1-{MAX_TICKS_PER_COMMAND}")
        return count

    @staticmethod
    def parse_save_path(args):
        """Return the save path argument or the default path.

        Args:
            args: Argument tokens.

        Returns:
            str: File path.
        """
        return args[0] if args else DEFAULT_SAVE_PATH
