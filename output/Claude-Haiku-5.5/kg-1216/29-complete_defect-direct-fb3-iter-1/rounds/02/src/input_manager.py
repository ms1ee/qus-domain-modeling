"""Command parsing, input validation and command history."""

import logging

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

LOGGER = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
    "hist": "history",
}

MAX_HISTORY = 200
MAP_MIN = 0
MAP_MAX = 800


class InputManager:
    """Reads, expands and parses user commands.

    Attributes:
        history: Previously entered (expanded) command lines.
    """

    def __init__(self):
        """Create an input manager with empty history."""
        self._history = []

    @property
    def history(self):
        """Return a copy of the command history list."""
        return list(self._history)

    def read_line(self, prompt="dispatch> "):
        """Read one line from standard input.

        Supports ``!!`` (repeat last command) and ``!N`` (repeat command N
        from the history list, 1-based).

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped (and possibly expanded) command line.

        Raises:
            EOFError: At end of input.
            KeyboardInterrupt: If the user interrupts input.
            ValueError: If a history shortcut cannot be expanded.
        """
        line = input(prompt).strip()
        if line == "!!":
            if not self._history:
                raise ValueError("no previous command to repeat")
            line = self._history[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self._history):
                raise ValueError(f"history entry {index} does not exist")
            line = self._history[index - 1]

        if line:
            self._history.append(line)
            if len(self._history) > MAX_HISTORY:
                del self._history[0]
        return line

    @staticmethod
    def parse_command(line):
        """Split a command line into a command name and arguments.

        Args:
            line: Raw command text.

        Returns:
            Tuple ``(command, args)``; command is lower-case and alias-resolved.
            Returns ``("", [])`` for blank lines.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        command = tokens[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates.

        Commas and whitespace are both accepted as separators.

        Args:
            tokens: Sequence of strings, e.g. ``["100", "200", "300", "400"]``.

        Returns:
            List of four integers ``[restaurant_x, restaurant_y, customer_x,
            customer_y]``.

        Raises:
            ValueError: If the count is wrong, a value is not an integer, or a
                value is outside 0-800.
        """
        text = " ".join(tokens).replace(",", " ")
        parts = text.split()
        if len(parts) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for part in parts:
            try:
                value = int(part)
            except ValueError as exc:
                raise ValueError(f"'{part}' is not an integer") from exc
            if not MAP_MIN <= value <= MAP_MAX:
                raise ValueError(
                    f"coordinate {value} is out of range ({MAP_MIN}-{MAP_MAX})"
                )
            values.append(value)
        return values
