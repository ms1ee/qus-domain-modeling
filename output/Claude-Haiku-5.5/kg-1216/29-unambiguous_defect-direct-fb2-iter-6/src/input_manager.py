"""Command parsing, coordinate validation and command history."""

import re

import config

try:  # optional: enables arrow-key editing and history on supported systems
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None


class InputError(ValueError):
    """Raised when user input cannot be parsed or is out of range."""


class InputManager:
    """Parse menu commands, shortcut keys and coordinate input.

    Attributes:
        history: Every accepted command line, oldest first.
    """

    ALIASES = {
        "start": "start", "a": "start", "1": "start",
        "status": "status", "s": "status", "2": "status",
        "orders": "orders", "o": "orders", "3": "orders",
        "riders": "riders", "r": "riders", "4": "riders",
        "map": "map", "m": "map", "5": "map",
        "tick": "tick", "t": "tick", "6": "tick",
        "history": "history", "hist": "history",
        "help": "help", "h": "help", "?": "help",
        "quit": "quit", "exit": "quit", "q": "quit",
    }

    def __init__(self):
        """Create an input manager with an empty history."""
        self.history = []

    def read_command(self, prompt="dispatch> "):
        """Read one command line from standard input.

        Supports ``!!`` (repeat last command) and ``!n`` (repeat the n-th
        command in history).

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            Tuple ``(command, args)`` or None for an empty line.

        Raises:
            InputError: If the command or history reference is invalid.
            EOFError: If the input stream ends.
        """
        line = input(prompt).strip()
        if not line:
            return None
        line = self._expand_history(line)
        self.history.append(line)
        tokens = line.split()
        word = tokens[0].lower()
        command = self.ALIASES.get(word)
        if command is None:
            raise InputError(f"unknown command '{word}'. Type 'help' for the menu.")
        return command, tokens[1:]

    def _expand_history(self, line):
        """Expand ``!!`` and ``!n`` history references."""
        if line == "!!":
            if not self.history:
                raise InputError("no previous command in history")
            return self.history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"no history entry {index}")
            return self.history[index - 1]
        return line

    def parse_coordinates(self, text):
        """Parse four integer coordinates separated by spaces or commas.

        Args:
            text: Text such as ``"100 200 300 400"`` or ``"100,200,300,400"``.

        Returns:
            List of four ints ``[restaurant_x, restaurant_y, customer_x,
            customer_y]``.

        Raises:
            InputError: If the count, type or range of values is wrong.
        """
        tokens = [tok for tok in re.split(r"[\s,]+", text.strip()) if tok]
        if len(tokens) != 4:
            raise InputError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer")
            if not 0 <= value <= config.MAP_SIZE:
                raise InputError(
                    f"coordinate {value} is outside the allowed range 0-{config.MAP_SIZE}"
                )
            values.append(value)
        return values

    @staticmethod
    def parse_tick_count(args):
        """Return the number of ticks requested by the ``tick`` command.

        Args:
            args: Remaining tokens of the command line.

        Raises:
            InputError: If the value is not an integer between 1 and 1000.
        """
        if not args:
            return 1
        try:
            count = int(args[0])
        except ValueError:
            raise InputError(f"'{args[0]}' is not an integer")
        if not 1 <= count <= 1000:
            raise InputError("tick count must be between 1 and 1000")
        return count
