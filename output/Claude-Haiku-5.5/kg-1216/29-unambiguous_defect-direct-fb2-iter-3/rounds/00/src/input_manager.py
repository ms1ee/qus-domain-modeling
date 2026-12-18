"""Command parsing, shortcut handling and input validation."""

import logging

from path_planner import MAP_SIZE

try:  # readline enables arrow-key command history on platforms that support it
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - not available on Windows
    readline = None

logger = logging.getLogger(__name__)

COMMANDS = {
    "start": ("start", "new", "n"),
    "status": ("status", "st"),
    "orders": ("orders", "o"),
    "riders": ("riders", "r"),
    "map": ("map", "m"),
    "wait": ("wait", "tick", "t"),
    "save": ("save",),
    "help": ("help", "h", "?"),
    "quit": ("quit", "exit", "q"),
}
_ALIAS_TO_COMMAND = {alias: cmd for cmd, aliases in COMMANDS.items() for alias in aliases}
MAX_HISTORY = 100


class InputManager:
    """Reads, expands, parses and validates user commands.

    Shortcut keys are listed in ``COMMANDS``. ``!!`` repeats the previous
    command and ``!n`` repeats the n-th command in the history.
    """

    PROMPT = "dispatch> "

    def __init__(self, reader=None):
        """Create the manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader or input
        self.history = []

    def read_line(self, prompt=PROMPT):
        """Read one line from the user and strip surrounding whitespace."""
        return self._reader(prompt).strip()

    def expand(self, line):
        """Resolve history shortcuts ``!!`` and ``!n``.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        if line == "!!":
            if not self.history:
                raise ValueError("no previous command in history")
            return self.history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if 1 <= index <= len(self.history):
                return self.history[index - 1]
            raise ValueError(f"history entry {index} does not exist")
        return line

    def record(self, line):
        """Store a command in the history, keeping the newest MAX_HISTORY entries."""
        if not line:
            return
        self.history.append(line)
        if len(self.history) > MAX_HISTORY:
            del self.history[: len(self.history) - MAX_HISTORY]

    def parse(self, line):
        """Split a command line into ``(command, arguments)``.

        Raises:
            ValueError: If the line is empty or the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise ValueError("empty command")
        command = _ALIAS_TO_COMMAND.get(tokens[0].lower())
        if command is None:
            raise ValueError(f"unknown command '{tokens[0]}'. Type 'help' for the command list.")
        return command, tokens[1:]

    def parse_coordinates(self, tokens):
        """Parse four integer coordinates ``rx ry cx cy`` (commas allowed).

        Raises:
            ValueError: If the count is wrong, a value is not an integer, or a
                value lies outside 0-800.
        """
        parts = " ".join(tokens).replace(",", " ").split()
        if len(parts) != 4:
            raise ValueError(
                f"expected 4 coordinates (restaurant x y, customer x y), got {len(parts)}"
            )
        values = []
        for part in parts:
            try:
                number = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
            if not 0 <= number <= MAP_SIZE:
                raise ValueError(f"coordinate {number} is out of range 0-{MAP_SIZE}")
            values.append(number)
        return values

    def parse_count(self, tokens, default, maximum):
        """Parse an optional positive integer argument.

        Raises:
            ValueError: If the argument is not an integer within 1..maximum.
        """
        if not tokens:
            return default
        try:
            count = int(tokens[0])
        except ValueError:
            raise ValueError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= count <= maximum:
            raise ValueError(f"count must be between 1 and {maximum}")
        return count
