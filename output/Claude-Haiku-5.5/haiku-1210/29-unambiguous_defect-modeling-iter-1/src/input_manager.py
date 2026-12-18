"""Command parsing, validation, shortcuts and command history."""

import constants as C


class InputManager:
    """Parses command lines and keeps the command history.

    Supported shortcuts: ``s`` (start), ``st`` (status), ``o`` (orders),
    ``r`` (riders), ``m`` (map), ``t`` (tick), ``w`` (save), ``h``/``?`` (help),
    ``hist`` (history), ``q``/``e`` (quit/exit). ``!!`` repeats the last
    command and ``!n`` repeats history entry ``n``.
    """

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
        "hist": "history",
        "q": "quit",
        "e": "exit",
    }

    COORD_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")

    def __init__(self):
        """Create an input manager with an empty history."""
        self.command_history = []

    def expand(self, raw):
        """Expand history references and strip whitespace.

        Args:
            raw: Raw line typed by the user.

        Returns:
            The command line to execute (may be an empty string).

        Raises:
            ValueError: If a history reference cannot be resolved.
        """
        line = raw.strip()
        if not line:
            return ""
        if line == "!!":
            if not self.command_history:
                raise ValueError("no previous command to repeat")
            return self.command_history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                raise ValueError(f"no history entry {index}")
            return self.command_history[index - 1]
        return line

    def record(self, line):
        """Append an executed command to the history."""
        self.command_history.append(line)

    def split(self, line):
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Non-empty command line.

        Returns:
            Tuple ``(command, args)`` where ``args`` is a list of strings.
        """
        parts = line.replace(",", " ").split()
        name = parts[0].lower()
        name = self.SHORTCUTS.get(name, name)
        return name, parts[1:]

    @staticmethod
    def parse_int(token, name):
        """Parse an integer token, raising a descriptive ValueError on failure."""
        try:
            return int(token)
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be an integer, got '{token}'") from None

    def parse_coordinates(self, tokens):
        """Validate four coordinate tokens.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List of four integers in the range 0-800.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        values = []
        for name, token in zip(self.COORD_NAMES, tokens):
            value = self.parse_int(token, name)
            if not 0 <= value <= C.MAP_SIZE:
                raise ValueError(
                    f"{name} = {value} is out of range 0-{C.MAP_SIZE}")
            values.append(value)
        return values
