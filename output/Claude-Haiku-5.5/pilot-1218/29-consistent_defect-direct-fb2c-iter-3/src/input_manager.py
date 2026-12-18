"""Command parsing, shortcut expansion, history, and input validation."""

import logging

try:
    import readline  # noqa: F401  (enables arrow-key history where available)
except ImportError:  # pragma: no cover - platform dependent
    readline = None

from order_model import INPUT_MAX, INPUT_MIN

logger = logging.getLogger(__name__)


class InputError(ValueError):
    """Raised when user input cannot be parsed or fails validation."""


class InputManager:
    """Reads, expands, and validates user commands."""

    COMMANDS = (
        "start", "status", "orders", "riders", "map", "tick",
        "save", "history", "help", "quit", "exit",
    )
    ALIASES = {
        "n": "start",
        "s": "status",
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
    HISTORY_LIMIT = 500
    TICK_LIMIT = 1000

    def __init__(self):
        """Create the input manager with an empty command history."""
        self.history = []

    def read_line(self, prompt):
        """Read one stripped line of user input.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped input line (may be empty).
        """
        return input(prompt).strip()

    def record(self, line):
        """Add a command to the history list (and readline when available).

        Args:
            line: The executed command line.
        """
        self.history.append(line)
        if len(self.history) > self.HISTORY_LIMIT:
            del self.history[0]
        if readline is not None:
            try:
                readline.add_history(line)
            except Exception:  # pragma: no cover - defensive
                logger.debug("readline history unavailable")

    def expand_history(self, line):
        """Expand history references: '!!' for the last command, '!n' for entry n.

        Args:
            line: Raw input line.

        Returns:
            The expanded command line, or ``line`` unchanged.

        Raises:
            InputError: If the reference is malformed or out of range.
        """
        if not line.startswith("!"):
            return line
        body = line[1:].strip()
        if body == "!":
            index = len(self.history)
        elif body.isdigit():
            index = int(body)
        else:
            raise InputError("history reference must look like !! or !3")
        if not 1 <= index <= len(self.history):
            raise InputError("no such history entry")
        return self.history[index - 1]

    def parse(self, line):
        """Split a command line into a canonical command and arguments.

        Args:
            line: Command line text.

        Returns:
            Tuple (command, args) where args is a list of strings.

        Raises:
            InputError: If the line is empty or the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("empty command")
        word = tokens[0].lower()
        command = self.ALIASES.get(word, word)
        if command not in self.COMMANDS:
            raise InputError(f"unknown command '{word}'. Type 'help' for the command list.")
        return command, tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List of four integers.

        Raises:
            InputError: If the count, type, or range is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                "start needs exactly 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer.") from None
            if not INPUT_MIN <= value <= INPUT_MAX:
                raise InputError(
                    f"coordinate {value} is outside the allowed range "
                    f"{INPUT_MIN}-{INPUT_MAX}."
                )
            values.append(value)
        return values

    def parse_tick_count(self, tokens):
        """Parse the optional tick count argument for the 'tick' command.

        Args:
            tokens: Argument tokens after the command name.

        Returns:
            Number of ticks to simulate (defaults to 1).

        Raises:
            InputError: If the value is not an integer in range.
        """
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer.") from None
        if not 1 <= count <= self.TICK_LIMIT:
            raise InputError(f"tick count must be between 1 and {self.TICK_LIMIT}.")
        return count

    def history_lines(self):
        """Return numbered history entries as a list of strings."""
        return [f"{index:>4}  {line}" for index, line in enumerate(self.history, start=1)]
