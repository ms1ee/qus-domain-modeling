"""Command parsing, shortcut resolution, coordinate validation and history."""

import atexit
import logging
import os

import config

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "load": "load",
    "history": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORDINATE_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]


class InputError(Exception):
    """Raised for invalid user input."""


class InputManager:
    """Reads and validates user input.

    Attributes:
        history: Recent raw command lines (for '!!' and '!n' recall).
    """

    MAX_HISTORY = 200

    def __init__(self, history_file=None):
        """Create the input manager and enable readline history if available.

        Args:
            history_file: Optional path used to persist readline history.
        """
        self.history = []
        self.history_file = history_file
        self._readline = None
        self._setup_readline()

    def _setup_readline(self):
        """Enable line editing and persistent readline history when available."""
        try:
            import readline
        except ImportError:
            return
        self._readline = readline
        try:
            if self.history_file and os.path.exists(self.history_file):
                readline.read_history_file(self.history_file)
            readline.set_history_length(500)
            if self.history_file:
                atexit.register(self._save_readline_history)
        except OSError as exc:
            logger.warning("Readline history unavailable: %s", exc)

    def _save_readline_history(self):
        """Persist readline history to the configured file."""
        try:
            self._readline.write_history_file(self.history_file)
        except OSError as exc:
            logger.warning("Could not save history: %s", exc)

    def read_line(self, prompt):
        """Read one line, expanding '!!' and '!n' history recalls.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped command line (may be empty).

        Raises:
            InputError: If a history recall refers to a missing entry.
        """
        raw = input(prompt).strip()
        if raw == "!!" or (raw.startswith("!") and raw[1:].isdigit()):
            if not self.history:
                raise InputError("No command history yet")
            if raw == "!!":
                expanded = self.history[-1]
            else:
                index = int(raw[1:])
                if not 1 <= index <= len(self.history):
                    raise InputError(f"No history entry {index}")
                expanded = self.history[index - 1]
            print(f"Repeating: {expanded}")
            raw = expanded
        if raw:
            self.history.append(raw)
            if len(self.history) > self.MAX_HISTORY:
                self.history = self.history[-self.MAX_HISTORY:]
        return raw

    def parse_command(self, line):
        """Split a command line into a canonical command and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple ``(command_name, argument_tokens)``.

        Raises:
            InputError: If the line is empty or the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            raise InputError("Empty command")
        name = tokens[0].lower()
        canonical = COMMAND_ALIASES.get(name)
        if canonical is None:
            raise InputError(f"Unknown command '{name}'. Type 'help' for a list of commands.")
        return canonical, tokens[1:]

    def parse_coordinates(self, tokens):
        """Parse and validate four integer coordinates.

        Accepts whitespace- or comma-separated values.

        Args:
            tokens: Iterable of string tokens.

        Returns:
            List of four ints in the range 0..MAP_SIZE.

        Raises:
            InputError: On wrong count, non-integer input or out-of-range value.
        """
        text = " ".join(tokens).replace(",", " ")
        parts = text.split()
        if len(parts) != 4:
            raise InputError("Expected 4 integer coordinates: "
                             f"restaurant_x restaurant_y customer_x customer_y "
                             f"(got {len(parts)} value(s))")
        values = []
        for label, part in zip(COORDINATE_LABELS, parts):
            try:
                value = int(part)
            except ValueError:
                raise InputError(f"{label} '{part}' is not an integer") from None
            if not 0 <= value <= config.MAP_SIZE:
                raise InputError(f"{label} {value} is outside the range "
                                 f"0-{config.MAP_SIZE}")
            values.append(value)
        return values

    def parse_count(self, tokens, default=1, maximum=None):
        """Parse an optional positive integer argument.

        Args:
            tokens: Argument tokens.
            default: Value used when no token is given.
            maximum: Optional upper bound.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the value is not a positive integer or exceeds the bound.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer") from None
        if value <= 0:
            raise InputError("Count must be a positive integer")
        if maximum is not None and value > maximum:
            raise InputError(f"Count must not exceed {maximum}")
        return value
