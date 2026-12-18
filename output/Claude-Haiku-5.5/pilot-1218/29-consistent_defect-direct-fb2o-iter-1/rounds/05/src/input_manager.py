"""Command parsing, shortcut keys, command history, and input validation."""

import re

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

from constants import INPUT_MAX, INPUT_MIN

COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
            "save", "history", "help", "quit", "exit")

ALIASES = {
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
    "x": "exit",
}

COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")
MAX_TICKS_PER_COMMAND = 10000


class CommandError(Exception):
    """Raised when user input cannot be parsed or executed."""


class InputManager:
    """Reads, expands, parses, and validates user commands."""

    MAX_HISTORY = 200

    def __init__(self, reader=input):
        """Create the input manager.

        Args:
            reader: Callable used to read a line of input (default: input).
        """
        self._reader = reader
        self.history = []

    def read_line(self, prompt):
        """Read one line of stripped input.

        Args:
            prompt: Prompt text.
        """
        return self._reader(prompt).strip()

    def read_tokens(self, prompt):
        """Read a line and split it into tokens on whitespace or commas.

        Args:
            prompt: Prompt text.
        """
        return [tok for tok in re.split(r"[\s,]+", self.read_line(prompt)) if tok]

    def record(self, line):
        """Append a command to the history, trimming old entries.

        Args:
            line: Command text that was executed.
        """
        self.history.append(line)
        if len(self.history) > self.MAX_HISTORY:
            del self.history[0:len(self.history) - self.MAX_HISTORY]

    def expand(self, line):
        """Expand history shortcuts ``!!`` and ``!n``.

        Args:
            line: Raw input line.

        Returns:
            The expanded command line.

        Raises:
            CommandError: If the referenced history entry does not exist.
        """
        if line == "!!":
            if not self.history:
                raise CommandError("No previous command in history.")
            return self.history[-1]
        match = re.fullmatch(r"!(\d+)", line)
        if match:
            index = int(match.group(1))
            if not 1 <= index <= len(self.history):
                raise CommandError(f"No history entry {index}.")
            return self.history[index - 1]
        return line

    @staticmethod
    def parse_command(line):
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Expanded command line.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            CommandError: If the command is unknown or the line is empty.
        """
        parts = line.split(maxsplit=1)
        if not parts:
            raise CommandError("Empty command.")
        name = parts[0].lower()
        name = ALIASES.get(name, name)
        if name not in COMMANDS:
            raise CommandError(f"Unknown command '{parts[0]}'. Type 'help'.")
        rest = parts[1] if len(parts) > 1 else ""
        args = [tok for tok in re.split(r"[\s,]+", rest) if tok]
        return name, args

    @staticmethod
    def parse_coordinates(tokens):
        """Validate and convert four coordinate tokens to integers.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List of four integers.

        Raises:
            CommandError: If the count, type, or range is wrong.
        """
        if len(tokens) != 4:
            raise CommandError(f"Expected 4 integer coordinates, got {len(tokens)}. "
                               "Format: start RX RY CX CY")
        values = []
        for label, token in zip(COORD_LABELS, tokens):
            try:
                value = int(token)
            except ValueError:
                raise CommandError(f"{label} '{token}' is not an integer.") from None
            if not INPUT_MIN <= value <= INPUT_MAX:
                raise CommandError(f"{label} {value} is out of range "
                                   f"{INPUT_MIN}-{INPUT_MAX}.")
            values.append(value)
        return values

    @staticmethod
    def parse_tick_count(args):
        """Parse the optional tick count argument of the ``tick`` command.

        Args:
            args: Argument list.

        Returns:
            Number of ticks to advance (defaults to 1).

        Raises:
            CommandError: If the value is not a valid positive integer.
        """
        if not args:
            return 1
        if len(args) > 1:
            raise CommandError("Usage: tick [count]")
        try:
            count = int(args[0])
        except ValueError:
            raise CommandError(f"Tick count '{args[0]}' is not an integer.") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise CommandError(f"Tick count must be between 1 and "
                               f"{MAX_TICKS_PER_COMMAND}.")
        return count
