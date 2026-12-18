"""Command parsing, input validation, shortcuts and command history."""

import logging

try:
    import readline  # noqa: F401  (enables line editing and history on supported systems)
except ImportError:  # pragma: no cover - readline is unavailable on some platforms
    readline = None

import config
from order_model import validate_coordinate

logger = logging.getLogger("dispatch.input")


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Reads and validates user commands.

    Supports shortcut keys (for example ``s`` for ``start``), repeating the
    last command with ``!!``, re-running a history entry with ``!n`` and
    listing history with ``history``.
    """

    SHORTCUTS = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "sv": "save",
        "h": "help",
        "?": "help",
        "q": "quit",
        "e": "exit",
        "hist": "history",
    }
    COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")

    def __init__(self, input_func=input, max_history=None):
        """Create the input manager.

        Args:
            input_func: Callable used to read a line (defaults to ``input``).
            max_history: Maximum number of history entries to keep.
        """
        self._input = input_func
        self.history = []
        self.max_history = max_history or config.MAX_HISTORY

    def read_command(self, prompt="dispatch> "):
        """Read one line of input, expanding history references.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            The stripped command line (may be empty).

        Raises:
            InputError: If a history reference cannot be resolved.
            EOFError: If input is closed.
        """
        line = self._input(prompt).strip()
        if line == "!!":
            if not self.history:
                raise InputError("No command in history to repeat")
            line = self.history[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"History entry {index} does not exist")
            line = self.history[index - 1]
        if line:
            self.history.append(line)
            overflow = len(self.history) - self.max_history
            if overflow > 0:
                del self.history[:overflow]
        return line

    def parse_command(self, line):
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple (command_name or None, list of argument tokens).
        """
        tokens = line.split()
        if not tokens:
            return None, []
        name = tokens[0].lower()
        name = self.SHORTCUTS.get(name, name)
        return name, tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List [restaurant_x, restaurant_y, customer_x, customer_y] of ints.

        Raises:
            InputError: If the count is wrong, a value is not an integer or
                a value is outside 0-800.
        """
        if len(tokens) != 4:
            raise InputError(
                f"Expected 4 integers (restaurant x y, customer x y), got {len(tokens)}"
            )
        values = []
        for label, token in zip(self.COORD_LABELS, tokens):
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"{label} must be an integer, got '{token}'")
            try:
                validate_coordinate(value, label)
            except ValueError as exc:
                raise InputError(str(exc))
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Interactively ask the user for the four coordinates.

        Returns:
            List [restaurant_x, restaurant_y, customer_x, customer_y] of ints.
        """
        print("Enter restaurant_x restaurant_y customer_x customer_y (0-800), e.g. 120 340 700 60:")
        line = self.read_command("order> ")
        return self.parse_coordinates(line.replace(",", " ").split())

    def format_history(self):
        """Return the command history as a numbered multi-line string."""
        if not self.history:
            return "History is empty."
        return "\n".join(f"{index:>3}  {entry}" for index, entry in enumerate(self.history, 1))
