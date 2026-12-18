"""Command parsing, shortcuts, history and input validation."""

import config


class InputError(ValueError):
    """Raised for invalid user input; the message is shown to the user."""


COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "history": "history", "h": "history",
    "help": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputManager:
    """Reads, resolves and validates user commands."""

    def __init__(self):
        """Create an input manager with an empty command history."""
        self.history = []

    @staticmethod
    def read_line(prompt):
        """Read one line from standard input."""
        return input(prompt)

    def record(self, line):
        """Append a command to the history, keeping the most recent entries."""
        self.history.append(line)
        if len(self.history) > config.HISTORY_LIMIT:
            del self.history[0]

    def resolve(self, line):
        """Parse a raw input line into ``(command, args, expanded_line)``.

        Supports shortcut keys (``s``, ``st``, ``o``, ``r``, ``m``, ``t``,
        ``h``, ``q``), ``!!`` to repeat the last command and ``!n`` to repeat
        history entry ``n`` (1-based).

        Raises:
            InputError: If the command is empty or unknown.
        """
        raw = line.strip()
        if raw == "!!":
            if not self.history:
                raise InputError("no command in history to repeat")
            raw = self.history[-1]
        elif raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"history entry {index} does not exist")
            raw = self.history[index - 1]

        parts = raw.split()
        if not parts:
            raise InputError("empty command")
        word = parts[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            raise InputError(f"unknown command '{parts[0]}' (type 'help')")
        return command, parts[1:], raw

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates ``restaurant_x restaurant_y customer_x customer_y``.

        Args:
            tokens: Sequence of strings.

        Returns:
            List of four integers.

        Raises:
            InputError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise InputError(f"expected 4 integers (got {len(tokens)}): "
                             "restaurant_x restaurant_y customer_x customer_y")
        values = []
        names = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
        for name, token in zip(names, tokens):
            try:
                value = int(token)
            except ValueError as exc:
                raise InputError(f"{name} must be an integer, got '{token}'") from exc
            if not 0 <= value <= config.MAP_SIZE:
                raise InputError(f"{name}={value} is outside the range 0-{config.MAP_SIZE}")
            values.append(value)
        return values

    @staticmethod
    def parse_steps(tokens):
        """Parse the optional tick count argument of the ``tick`` command."""
        if not tokens:
            return 1
        try:
            steps = int(tokens[0])
        except ValueError as exc:
            raise InputError(f"tick count must be an integer, got '{tokens[0]}'") from exc
        if not 1 <= steps <= config.MAX_TICKS_PER_COMMAND:
            raise InputError(f"tick count must be between 1 and {config.MAX_TICKS_PER_COMMAND}")
        return steps
