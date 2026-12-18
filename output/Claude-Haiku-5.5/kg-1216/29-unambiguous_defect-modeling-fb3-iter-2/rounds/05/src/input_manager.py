"""Command parsing, input validation and command history."""

import logging
import re

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 800
COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")

COMMAND_ALIASES = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "x": "exit",
    "q": "quit",
    "hist": "history",
}


class InputManager:
    """Reads, normalises and validates user commands.

    Attributes:
        command_history (list): Every non-empty command entered so far.
    """

    def __init__(self):
        """Create the input manager and enable line editing if available."""
        self.command_history = []
        try:
            import readline  # noqa: F401  (enables arrow-key history on Unix)
        except ImportError:
            logger.debug("readline not available; history editing disabled")

    def read_command(self, prompt="dispatch> "):
        """Read one line from the user.

        Args:
            prompt: Prompt string displayed to the user.

        Returns:
            The stripped input line (may be empty).

        Raises:
            EOFError: If the input stream is closed.
        """
        line = input(prompt).strip()
        if line:
            self.command_history.append(line)
        return line

    @staticmethod
    def resolve(line):
        """Split a line into a canonical command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple (command, args) where command is lower-case and args is a
            list of strings.
        """
        parts = line.split()
        if not parts:
            return "", []
        command = parts[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, parts[1:]

    @staticmethod
    def parse_coordinate(token, label="coordinate"):
        """Validate one coordinate token.

        Args:
            token: String token supposed to hold an integer.
            label: Name used in error messages.

        Returns:
            The integer value.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        if not re.fullmatch(r"[+-]?\d+", token):
            raise ValueError(f"{label} must be an integer, got '{token}'")
        value = int(token)
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"{label} must be within {COORD_MIN}-{COORD_MAX}, got {value}"
            )
        return value

    def parse_coordinate_tokens(self, tokens):
        """Validate four coordinate tokens.

        Args:
            tokens: List of four strings.

        Returns:
            List of four ints.

        Raises:
            ValueError: If the count or any value is invalid.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise ValueError("start needs exactly 4 integers: "
                             "restaurant_x restaurant_y customer_x customer_y")
        return [self.parse_coordinate(t, COORD_LABELS[i])
                for i, t in enumerate(tokens)]

    def prompt_coordinates(self):
        """Interactively ask for the four coordinates, re-prompting on error.

        Returns:
            List of four validated ints.
        """
        values = []
        for label in COORD_LABELS:
            while True:
                raw = input(f"  {label} ({COORD_MIN}-{COORD_MAX}): ").strip()
                try:
                    values.append(self.parse_coordinate(raw, label))
                    break
                except ValueError as exc:
                    print(f"Invalid input: {exc}")
        return values
