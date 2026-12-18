"""Command parsing, input validation and command history.

Commands are case-insensitive and may be abbreviated through the alias table.
``!!`` repeats the previous command. Coordinates must be integers between 0
and 1000 inclusive.
"""

COORD_MIN = 0
COORD_MAX = 1000


class InputError(ValueError):
    """Raised when user input cannot be understood or is out of range."""


class InputManager:
    """Parse command lines and keep a bounded command history.

    Attributes:
        history: Recently executed command lines, oldest first.
    """

    COMMANDS = (
        "start",
        "status",
        "orders",
        "riders",
        "map",
        "tick",
        "save",
        "history",
        "help",
        "quit",
        "exit",
    )

    ALIASES = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "w": "save",
        "hist": "history",
        "h": "help",
        "?": "help",
        "q": "quit",
        "x": "exit",
    }

    def __init__(self, history_limit: int = 200):
        """Create an input manager.

        Args:
            history_limit: Maximum number of history entries kept.
        """
        self.history = []
        self._history_limit = history_limit

    def expand(self, line: str) -> str:
        """Return the executable form of ``line``, expanding ``!!``.

        Args:
            line: Raw user input.

        Returns:
            Stripped command text.

        Raises:
            InputError: If ``!!`` is used with an empty history.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.history:
                raise InputError("No previous command to repeat.")
            return self.history[-1]
        return stripped

    def record(self, line: str) -> None:
        """Append a non-empty command line to the history.

        Args:
            line: Command text to record.
        """
        if not line:
            return
        self.history.append(line)
        if len(self.history) > self._history_limit:
            del self.history[0]

    def split(self, line: str):
        """Split a command line into a canonical command and arguments.

        Args:
            line: Command text.

        Returns:
            Tuple ``(command, args)``. ``command`` is None for empty input.

        Raises:
            InputError: If the command is unknown.
        """
        parts = line.split()
        if not parts:
            return None, []
        word = parts[0].lower()
        command = self.ALIASES.get(word, word)
        if command not in self.COMMANDS:
            raise InputError(
                f"Unknown command '{parts[0]}'. Type 'help' for the command list."
            )
        return command, parts[1:]

    @staticmethod
    def parse_int(token: str, name: str) -> int:
        """Convert a token to an integer with a clear error message.

        Args:
            token: Text to convert.
            name: Field name used in error messages.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the token is not an integer.
        """
        try:
            return int(token)
        except ValueError as exc:
            raise InputError(
                f"{name} must be an integer, got '{token}'."
            ) from exc

    @classmethod
    def parse_coordinates(cls, tokens) -> list:
        """Validate four coordinates: restaurant x/y then customer x/y.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List of four integers.

        Raises:
            InputError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected 4 integers (restaurant x y, customer x y), "
                f"got {len(tokens)}."
            )
        names = ("restaurant x", "restaurant y", "customer x", "customer y")
        values = []
        for token, name in zip(tokens, names):
            value = cls.parse_int(token, name)
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(
                    f"{name} {value} is out of range "
                    f"{COORD_MIN}-{COORD_MAX}."
                )
            values.append(value)
        return values
