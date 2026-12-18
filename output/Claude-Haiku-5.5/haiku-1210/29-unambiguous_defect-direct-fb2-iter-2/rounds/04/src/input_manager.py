"""Command parsing, shortcut keys, command history and input validation."""

from globalvar import MAP_SIZE


class InputError(Exception):
    """Raised when user input is malformed or out of range."""


COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
            "save", "history", "help", "quit", "exit")

ALIASES = {
    "s": "start",
    "st": "status",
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


class InputManager:
    """Reads, expands and parses user commands.

    Shortcut keys:
        ``!!`` repeats the previous command; ``!n`` repeats command number n.
        Single-letter aliases such as ``s`` (start) or ``m`` (map) are accepted.

    Attributes:
        history (list[str]): Previously entered commands.
    """

    def __init__(self, reader=input):
        """Create the input manager.

        Args:
            reader (callable): Function used to read a line (default ``input``).
        """
        self._reader = reader
        self.history = []

    def read_line(self, prompt="dispatch> "):
        """Read a command line, expand shortcuts and record it in history.

        Args:
            prompt (str): Prompt text.

        Returns:
            str: The expanded, stripped command text (may be empty).

        Raises:
            InputError: If a history shortcut cannot be resolved.
        """
        text = self.expand_shortcut(self.ask(prompt))
        if text:
            self.history.append(text)
        return text

    def ask(self, prompt):
        """Read a raw line without recording it in history.

        Args:
            prompt (str): Prompt text.

        Returns:
            str: Stripped input line.
        """
        return self._reader(prompt).strip()

    def expand_shortcut(self, raw):
        """Resolve ``!!`` and ``!n`` history shortcuts.

        Args:
            raw (str): Raw input line.

        Returns:
            str: The expanded command or ``raw`` unchanged.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        if raw == "!!":
            if not self.history:
                raise InputError("No previous command in history.")
            return self.history[-1]
        if raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"History entry {index} does not exist.")
            return self.history[index - 1]
        return raw

    def parse_command(self, text):
        """Split a command line into a canonical command and its arguments.

        Args:
            text (str): Command text.

        Returns:
            tuple[str, list[str]]: (command name, argument tokens).

        Raises:
            InputError: If the command is empty or unknown.
        """
        parts = text.split()
        if not parts:
            raise InputError("Empty command.")
        name = ALIASES.get(parts[0].lower(), parts[0].lower())
        if name not in COMMANDS:
            raise InputError(
                f"Unknown command '{parts[0]}'. Type 'help' for a list of commands.")
        if name == "exit":
            name = "quit"
        return name, parts[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates in the range 0-800.

        Commas are accepted as separators, e.g. ``100,200 300,400``.

        Args:
            tokens (list[str]): Raw coordinate tokens.

        Returns:
            list[int]: [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        cleaned = " ".join(tokens).replace(",", " ").split()
        if len(cleaned) != 4:
            raise InputError(
                "Expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y.")
        values = []
        for token in cleaned:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer.") from None
            if not 0 <= value <= MAP_SIZE:
                raise InputError(
                    f"Coordinate {value} is out of range 0-{MAP_SIZE}.")
            values.append(value)
        return values
