"""Command parsing, shortcut expansion, history and input validation."""

import logging

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    pass

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}
COORD_MIN = 0
COORD_MAX = 800


class InputManager:
    """Reads and validates user commands and coordinates."""

    def __init__(self, reader=input):
        """Create an input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader
        self.history = []

    def read_line(self, prompt="> "):
        """Read a stripped line and record it in history.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped input line.
        """
        line = self._reader(prompt).strip()
        if line:
            self.history.append(line)
        return line

    def expand_shortcut(self, line):
        """Expand '!!' and '!n' history shortcuts.

        Args:
            line: Raw input line.

        Returns:
            The expanded command text.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        if line == "!!":
            if len(self.history) < 2:
                raise ValueError("No previous command to repeat.")
            return self.history[-2]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"No history entry {index}.")
            return self.history[index - 1]
        return line

    @staticmethod
    def parse_command(line):
        """Split a command line into a canonical command and arguments.

        Args:
            line: Command text.

        Returns:
            Tuple ``(command, args)``; ``(None, [])`` for an empty line.

        Raises:
            ValueError: If the command is unknown.
        """
        parts = line.split()
        if not parts:
            return None, []
        word = parts[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            raise ValueError(f"Unknown command '{word}'. Type 'help'.")
        return command, parts[1:]

    def read_command(self):
        """Prompt for one command and parse it.

        Returns:
            Tuple ``(command, args)``; command is None for empty input.

        Raises:
            EOFError: When the input stream is closed.
            ValueError: For invalid commands or shortcuts.
        """
        raw = self.read_line("dispatch> ")
        expanded = self.expand_shortcut(raw)
        if expanded != raw and self.history:
            self.history[-1] = expanded
        return self.parse_command(expanded)

    @staticmethod
    def validate_coordinates(values):
        """Validate four integer coordinates in the range 0-800.

        Args:
            values: Sequence of four raw tokens.

        Returns:
            List of four integers.

        Raises:
            ValueError: On wrong count, non-integer, or out-of-range values.
        """
        if len(values) != 4:
            raise ValueError("Expected 4 coordinates: restaurant_x "
                             "restaurant_y customer_x customer_y.")
        result = []
        for raw in values:
            try:
                value = int(raw)
            except (TypeError, ValueError):
                raise ValueError(f"'{raw}' is not an integer.") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(f"Coordinate {value} is out of range "
                                 f"{COORD_MIN}-{COORD_MAX}.")
            result.append(value)
        return result

    def read_order_coordinates(self, initial_tokens=()):
        """Collect four coordinates, prompting for missing ones.

        Args:
            initial_tokens: Tokens already typed after the command.

        Returns:
            Validated list of four integers.

        Raises:
            ValueError: If too many tokens were supplied or validation fails.
        """
        tokens = list(initial_tokens)
        while len(tokens) < 4:
            line = self.read_line("Enter restaurant x y and customer x y > ")
            tokens.extend(line.split())
        if len(tokens) > 4:
            raise ValueError(f"Expected 4 coordinates, got {len(tokens)}.")
        return self.validate_coordinates(tokens)
