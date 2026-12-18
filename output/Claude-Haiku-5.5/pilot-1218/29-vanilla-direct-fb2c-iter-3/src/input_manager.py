"""Command parsing, shortcut resolution, history and input validation."""

import logging

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 800


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Parses user commands and validates coordinate input."""

    COMMANDS = {
        "start", "status", "orders", "riders", "map",
        "tick", "save", "history", "help", "quit", "exit",
    }

    ALIASES = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "v": "save",
        "h": "help",
        "?": "help",
        "q": "quit",
        "e": "exit",
    }

    def __init__(self, reader=input):
        """Create the manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self.history = []
        self._reader = reader
        self._setup_readline()

    @staticmethod
    def _setup_readline():
        """Enable arrow-key editing and history when readline is available."""
        try:
            import readline  # noqa: F401  pylint: disable=unused-import
        except ImportError:
            logger.debug("readline not available; history disabled")

    def read_line(self, prompt):
        """Read one line of input and record it in history.

        Args:
            prompt: Prompt text.

        Returns:
            The raw line (without trailing newline).

        Raises:
            EOFError: On end of input.
        """
        line = self._reader(prompt)
        if line.strip():
            self.history.append(line.strip())
        return line

    def parse(self, line):
        """Split a line into a canonical command name and arguments.

        Args:
            line: Raw user input.

        Returns:
            Tuple ``(command, args)``; command is "" for blank input.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        command = self.ALIASES.get(word, word)
        if command not in self.COMMANDS:
            raise InputError(f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate exactly four integer coordinates in the range 0-800.

        Brackets and commas are ignored, so ``[100, 200, 300, 400]`` is accepted.

        Args:
            tokens: List of string tokens.

        Returns:
            List of four ints.

        Raises:
            InputError: If the count, type or range is invalid.
        """
        cleaned = []
        for token in tokens:
            cleaned.extend(part for part in token.replace("[", " ").replace("]", " ")
                           .replace(",", " ").split() if part)
        if len(cleaned) != 4:
            raise InputError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in cleaned:
            try:
                value = int(token)
            except ValueError as exc:
                raise InputError(f"'{token}' is not an integer") from exc
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(
                    f"Coordinate {value} out of range {COORD_MIN}-{COORD_MAX}"
                )
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Interactively ask for four coordinates and validate them."""
        line = self.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y: "
        )
        return self.parse_coordinates(line.split())

    @staticmethod
    def parse_positive_int(tokens, default, maximum):
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens.
            default: Value used when no token is given.
            maximum: Upper bound (inclusive).

        Returns:
            The parsed integer.

        Raises:
            InputError: If the value is not an integer or out of bounds.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError as exc:
            raise InputError(f"'{tokens[0]}' is not an integer") from exc
        if not 1 <= value <= maximum:
            raise InputError(f"Value must be between 1 and {maximum}")
        return value
