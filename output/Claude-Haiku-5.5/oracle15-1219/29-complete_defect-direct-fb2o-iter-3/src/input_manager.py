"""Command parsing, shortcut resolution, history and input validation."""

import logging

from config import SETTINGS

logger = logging.getLogger("dispatch.input")

COMMANDS = ("start", "status", "orders", "riders", "map", "help", "quit", "exit")

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HISTORY_LIMIT = 100


class InputManager:
    """Parses user commands and validates coordinate input.

    Supports shortcut keys (see COMMAND_ALIASES), '!!' to repeat the last
    command, and readline-based line editing/history when available.
    """

    def __init__(self):
        """Initialize command history and optional readline support."""
        self.history = []
        self.readline_enabled = self._enable_readline()

    @staticmethod
    def _enable_readline():
        """Enable readline line editing if the platform supports it.

        Returns:
            bool: True if readline was loaded.
        """
        try:
            import readline  # noqa: F401
        except ImportError:
            return False
        return True

    def read_line(self, prompt="dispatch> "):
        """Read one line of user input.

        Args:
            prompt: Prompt text.

        Returns:
            str: The raw input line.

        Raises:
            EOFError: When input is closed.
        """
        return input(prompt)

    def parse(self, line):
        """Parse a raw command line into a command name and arguments.

        Args:
            line: Raw user input.

        Returns:
            tuple[str | None, list[str]]: Canonical command (or None for blank
            input) and argument tokens.

        Raises:
            ValueError: If the command is unknown or there is no history.
        """
        text = line.strip()
        if not text:
            return None, []
        if text == "!!":
            if not self.history:
                raise ValueError("No previous command to repeat.")
            text = self.history[-1]

        tokens = text.replace(",", " ").split()
        word = tokens[0].lower()
        command = COMMAND_ALIASES.get(word, word)
        if command not in COMMANDS:
            raise ValueError(f"Unknown command '{word}'. Type 'help' for the command list.")
        self._remember(text)
        return command, tokens[1:]

    def _remember(self, text):
        """Store a command in history, respecting the history limit.

        Args:
            text: Command text.

        Returns:
            None
        """
        self.history.append(text)
        if len(self.history) > HISTORY_LIMIT:
            del self.history[0]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            list[int]: [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise ValueError(f"Expected 4 integer coordinates, got {len(tokens)}.")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"'{token}' is not an integer.") from None
            if not 0 <= value <= SETTINGS["map_size"]:
                raise ValueError(
                    f"Coordinate {value} is out of range 0-{SETTINGS['map_size']}."
                )
            values.append(value)
        return values

    def prompt_coordinates(self, read_func):
        """Interactively ask for four coordinates until valid or cancelled.

        Args:
            read_func: Callable accepting a prompt and returning input text.

        Returns:
            list[int] or None: Validated coordinates, or None if cancelled.
        """
        prompt = (
            "Enter restaurant_x restaurant_y customer_x customer_y "
            "(blank to cancel): "
        )
        while True:
            line = read_func(prompt).strip()
            if not line:
                return None
            try:
                return self.parse_coordinates(line.replace(",", " ").split())
            except ValueError as exc:
                print(f"Invalid input: {exc} Please try again.")
