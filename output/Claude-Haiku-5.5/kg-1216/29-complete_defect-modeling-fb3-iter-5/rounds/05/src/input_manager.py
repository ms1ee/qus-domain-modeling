"""Input manager: command parsing, validation and command history."""

from typing import List, Tuple

try:  # readline gives arrow-key editing and history on Unix-like systems
    import readline  # noqa: F401
    _READLINE = readline
except ImportError:  # pragma: no cover - platform dependent
    _READLINE = None

COMMANDS = {
    "start", "status", "orders", "riders", "map", "tick", "check",
    "save", "history", "help", "quit", "exit",
}

SHORTCUTS = {
    "s": "start",
    "t": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "k": "tick",
    "c": "check",
    "w": "save",
    "h": "history",
    "?": "help",
    "q": "quit",
}

COORDINATE_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
MIN_COORDINATE = 0
MAX_COORDINATE = 800


class InputManager:
    """Reads, validates and records user commands.

    Attributes:
        command_history: Commands entered so far, oldest first.
    """

    MAX_HISTORY = 500

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.command_history: List[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped input line.

        Raises:
            EOFError: If input is closed.
        """
        return input(prompt).strip()

    def record(self, line: str) -> None:
        """Store a command in the history and in readline when available.

        Args:
            line: Command line entered by the user.
        """
        self.command_history.append(line)
        if len(self.command_history) > self.MAX_HISTORY:
            del self.command_history[: len(self.command_history) - self.MAX_HISTORY]
        if _READLINE is not None:
            try:
                _READLINE.add_history(line)
            except Exception:  # history is a convenience only
                pass

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a command name and arguments.

        Shortcut keys are expanded to full command names.

        Args:
            line: Raw command line.

        Returns:
            Tuple (command, arguments). The command is "" for blank lines.

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        command = SHORTCUTS.get(name, name)
        if command not in COMMANDS:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
        return command, tokens[1:]

    def parse_int(self, token: str, name: str) -> int:
        """Convert a token to an integer with a clear error message.

        Args:
            token: Text to convert.
            name: Name of the value used in error messages.

        Returns:
            The integer value.

        Raises:
            ValueError: If the token is not an integer.
        """
        try:
            return int(token)
        except ValueError:
            raise ValueError(f"{name} must be an integer, got '{token}'") from None

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate the four order coordinates.

        Args:
            tokens: Exactly four tokens: restaurant_x restaurant_y
                customer_x customer_y.

        Returns:
            List of four integers in the range 0-800.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y "
                f"(got {len(tokens)})"
            )
        values: List[int] = []
        for name, token in zip(COORDINATE_NAMES, tokens):
            value = self.parse_int(token, name)
            if not MIN_COORDINATE <= value <= MAX_COORDINATE:
                raise ValueError(
                    f"{name} must be in range {MIN_COORDINATE}-{MAX_COORDINATE}, got {value}"
                )
            values.append(value)
        return values
