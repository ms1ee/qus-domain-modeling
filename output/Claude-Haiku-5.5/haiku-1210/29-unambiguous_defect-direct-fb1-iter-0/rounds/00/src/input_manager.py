"""Command parsing, shortcut resolution, and input validation."""

from constants import MAP_SIZE

COMMAND_ALIASES = {
    "start": "start",
    "n": "start",
    "new": "start",
    "status": "status",
    "s": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "help": "help",
    "h": "help",
    "?": "help",
    "history": "history",
    "hist": "history",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads commands from the user and validates their arguments."""

    def __init__(self, reader=input):
        """Create the input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
                Importing ``readline`` (when available) enables line editing
                and arrow-key command history for ``input``.
        """
        self._reader = reader
        self.history = []
        self._setup_readline()

    @staticmethod
    def _setup_readline():
        """Enable line editing and history when the platform supports it."""
        try:
            import readline  # noqa: F401  (side effect: enables editing)
        except ImportError:
            pass

    def read_command(self, prompt="dispatch> "):
        """Read one raw command line, resolving the ``!!`` shortcut.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped command line (may be empty).

        Raises:
            InputError: If ``!!`` is used with an empty history.
        """
        raw = self._reader(prompt).strip()
        if raw == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            raw = self.history[-1]
        if raw and (not self.history or self.history[-1] != raw):
            self.history.append(raw)
        return raw

    @staticmethod
    def parse_line(line):
        """Split a command line into a canonical command and arguments.

        Args:
            line: Raw command text.

        Returns:
            Tuple ``(command, args)``; ``command`` is None when unknown or
            the line is empty.
        """
        parts = line.split()
        if not parts:
            return None, []
        command = COMMAND_ALIASES.get(parts[0].lower())
        return command, parts[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List of four integers.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise InputError(
                f"expected 4 integers (restaurant x y, customer x y), "
                f"got {len(tokens)}")
        values = []
        names = ("restaurant x", "restaurant y", "customer x", "customer y")
        for name, token in zip(names, tokens):
            try:
                value = int(token)
            except ValueError:
                raise InputError(
                    f"{name} must be an integer, got '{token}'") from None
            if not 0 <= value <= MAP_SIZE:
                raise InputError(
                    f"{name} {value} is outside the range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Interactively ask for the four coordinates until valid.

        Returns:
            List of four integers, or None if the user entered a blank line.
        """
        prompt = ("Enter restaurant_x restaurant_y customer_x customer_y "
                  "(blank to cancel): ")
        while True:
            raw = self._reader(prompt).strip()
            if not raw:
                return None
            try:
                return self.parse_coordinates(raw.split())
            except InputError as exc:
                print(f"Input error: {exc}. Please try again.")
