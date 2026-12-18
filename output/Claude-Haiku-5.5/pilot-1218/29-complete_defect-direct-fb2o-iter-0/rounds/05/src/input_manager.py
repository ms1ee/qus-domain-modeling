"""Command parsing, shortcut handling, history and input validation."""

import logging

import config

try:  # Enables arrow-key editing and history on Unix-like systems.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows
    readline = None

logger = logging.getLogger(__name__)


class CommandError(ValueError):
    """Raised for malformed or unknown user input."""


class InputManager:
    """Reads, expands and validates user commands.

    Shortcut keys:
        Aliases such as ``s`` (start), ``st`` (status), ``m`` (map).
        ``!!`` repeats the previous command, ``!n`` repeats history entry n.
    """

    COMMANDS = (
        "start",
        "status",
        "orders",
        "riders",
        "map",
        "tick",
        "save",
        "history",
        "help",
        "quit",
        "exit",
    )

    ALIASES = {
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

    def __init__(self, input_func=None):
        """Create the input manager.

        Args:
            input_func (callable | None): Function used to read a line; defaults
                to the built-in ``input``. Injectable for testing.
        """
        self._input = input_func or input
        self.history = []

    def read_line(self, prompt="> "):
        """Read one line, expanding history shortcuts and recording it.

        Args:
            prompt (str): Prompt text.

        Returns:
            str: The stripped (and possibly expanded) command line.

        Raises:
            CommandError: If a history shortcut cannot be resolved.
        """
        line = self._input(prompt).strip()
        expanded = self._expand_history(line)
        if expanded:
            self.history.append(expanded)
        return expanded

    def _expand_history(self, line):
        """Resolve ``!!`` and ``!n`` shortcuts."""
        if line == "!!":
            if not self.history:
                raise CommandError("No previous command to repeat.")
            return self.history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise CommandError(f"No history entry #{index}.")
            return self.history[index - 1]
        return line

    @classmethod
    def parse_command(cls, line):
        """Split a command line into a canonical command name and arguments.

        Args:
            line (str): Raw command line.

        Returns:
            tuple[str | None, list[str]]: Command name (None for blank input)
            and argument tokens.

        Raises:
            CommandError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return None, []
        name = tokens[0].lower()
        name = cls.ALIASES.get(name, name)
        if name not in cls.COMMANDS:
            raise CommandError(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates.

        Accepts separators such as spaces, commas or brackets, e.g.
        ``100 200 300 400`` or ``[100,200,300,400]``.

        Args:
            tokens (iterable[str]): Coordinate tokens.

        Returns:
            tuple[tuple[int, int], tuple[int, int]]: Restaurant and customer
            ``(x, y)`` pairs.

        Raises:
            CommandError: On wrong count, non-integer or out-of-range values.
        """
        text = " ".join(tokens)
        for sep in (",", "[", "]"):
            text = text.replace(sep, " ")
        parts = text.split()
        if len(parts) != 4:
            raise CommandError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise CommandError(f"'{part}' is not an integer.") from None
            if not 0 <= value <= config.MAP_SIZE:
                raise CommandError(
                    f"Coordinate {value} is out of range 0-{config.MAP_SIZE}."
                )
            values.append(value)
        return (values[0], values[1]), (values[2], values[3])

    def format_history(self):
        """Return the numbered command history as text."""
        if not self.history:
            return "History is empty."
        return "\n".join(f"{i:>4}  {cmd}" for i, cmd in enumerate(self.history, 1))
