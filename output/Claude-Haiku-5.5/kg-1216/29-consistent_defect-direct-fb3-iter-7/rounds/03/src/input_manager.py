"""Command parsing, shortcuts, history and input validation."""

from order import OrderManager


class CommandError(Exception):
    """Raised when user input is invalid."""


class InputManager:
    """Parses command lines and keeps a command history."""

    COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
                "save", "check", "history", "help", "quit")
    ALIASES = {
        "exit": "quit",
        "q": "quit",
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "w": "save",
        "c": "check",
        "h": "help",
        "?": "help",
        "hi": "history",
    }

    def __init__(self, max_history: int = 100) -> None:
        """Create the input manager.

        Args:
            max_history: Maximum number of remembered commands.
        """
        self.history = []
        self.max_history = max_history

    def _remember(self, text: str) -> None:
        """Store a command line in the history, trimming old entries."""
        self.history.append(text)
        if len(self.history) > self.max_history:
            del self.history[:len(self.history) - self.max_history]

    def parse(self, line: str):
        """Parse a raw input line.

        Supports ``!!`` (repeat last command) and ``!N`` (repeat history
        entry N), plus single-letter shortcuts from ``ALIASES``.

        Args:
            line: Raw text entered by the user.

        Returns:
            ``(command, args)`` tuple, or None for an empty line.

        Raises:
            CommandError: If the command is unknown or a history reference is invalid.
        """
        text = line.strip()
        if not text:
            return None
        if text == "!!":
            if not self.history:
                raise CommandError("No command in history to repeat.")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise CommandError(f"History entry {index} does not exist.")
            text = self.history[index - 1]
        self._remember(text)

        tokens = text.split()
        word = tokens[0].lower()
        command = self.ALIASES.get(word, word)
        if command not in self.COMMANDS:
            raise CommandError(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens) -> list:
        """Parse and validate four integer coordinates.

        Commas and spaces are both accepted as separators.

        Args:
            tokens: Iterable of string tokens.

        Returns:
            List of four ints.

        Raises:
            CommandError: If the count, type or range is invalid.
        """
        text = " ".join(tokens).replace(",", " ")
        parts = text.split()
        if len(parts) != 4:
            raise CommandError("Please enter exactly four integers: "
                               "restaurant_x restaurant_y customer_x customer_y.")
        values = []
        for part in parts:
            try:
                values.append(int(part))
            except ValueError:
                raise CommandError(f"'{part}' is not an integer.") from None
        try:
            return OrderManager.validate_coordinates(values)
        except ValueError as exc:
            raise CommandError(str(exc).capitalize() + ".") from None

    def history_lines(self) -> list:
        """Return numbered history lines for display."""
        return [f"{index:>3}  {entry}" for index, entry in enumerate(self.history, 1)]
