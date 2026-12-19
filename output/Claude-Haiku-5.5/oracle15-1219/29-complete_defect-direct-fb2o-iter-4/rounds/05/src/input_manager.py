"""Command parsing, shortcut resolution, history, and input validation."""

import logging

from grid import MAP_SIZE

try:  # readline gives arrow-key history on Unix-like systems
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

logger = logging.getLogger(__name__)

COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
            "history", "help", "quit", "exit")

COMMAND_ALIASES = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputError(Exception):
    """Raised for malformed or invalid user input."""


class InputManager:
    """Reads, expands, and parses user commands.

    Supports shortcut keys (see COMMAND_ALIASES), '!!' to repeat the last
    command, '!n' to repeat command number n from history, and an in-memory
    command history.
    """

    def __init__(self, reader=None):
        """Create the manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self.reader = reader or input
        self.history = []

    def read_line(self, prompt="> "):
        """Read one raw line, expanding history references.

        Returns:
            str: The command text (possibly empty).

        Raises:
            InputError: If a history reference cannot be resolved.
            EOFError: At end of input.
        """
        line = self.reader(prompt).strip()
        if line == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            line = self.history[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if index < 1 or index > len(self.history):
                raise InputError(f"no command number {index} in history")
            line = self.history[index - 1]

        if line:
            self.history.append(line)
            if readline is not None:
                readline.add_history(line)
        return line

    def parse(self, line):
        """Split a command line into (command, arguments).

        Returns:
            tuple[str, list[str]]: Canonical command name and argument tokens.

        Raises:
            InputError: If the line is empty or the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("empty command")
        word = tokens[0].lower()
        command = COMMAND_ALIASES.get(word, word)
        if command not in COMMANDS:
            raise InputError(f"unknown command '{word}'. Type 'help' for a list.")
        return command, tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinate tokens.

        Returns:
            list[int]: [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            InputError: If the count, type, or range is wrong.
        """
        if len(tokens) != 4:
            raise InputError("expected 4 coordinates: "
                             "restaurant_x restaurant_y customer_x customer_y")
        values = []
        labels = ("restaurant x", "restaurant y", "customer x", "customer y")
        for label, token in zip(labels, tokens):
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"{label} '{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"{label} {value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Interactively ask for the four coordinates, re-prompting on error.

        Returns:
            list[int]: Validated coordinates.
        """
        labels = ("Restaurant x", "Restaurant y", "Customer x", "Customer y")
        values = []
        for label in labels:
            while True:
                token = self.reader(f"{label} (0-{MAP_SIZE}): ").strip()
                try:
                    values.append(self.parse_coordinates([token] * 4)[0])
                    break
                except InputError as exc:
                    print(f"Error: {exc.args[0].split(' ', 1)[0]} "
                          f"{label.lower()} must be an integer in 0-{MAP_SIZE}")
                    logger.debug("Invalid coordinate input %r: %s", token, exc)
        return values
