"""Command-line input parsing, validation, shortcuts and history."""

import logging

import config as cfg

try:  # Optional: enables arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

LOGGER = logging.getLogger("fooddispatch.input")

PROMPT = "dispatch> "
MAX_TICKS_PER_COMMAND = 1000

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "history": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputError(ValueError):
    """Raised for malformed or invalid user input."""


class InputManager:
    """Reads and validates user commands.

    Attributes:
        history (list[str]): Previously entered command lines.
    """

    def __init__(self, reader=input):
        """Create the manager.

        Args:
            reader (Callable[[str], str]): Function used to read a line.
        """
        self.history = []
        self._reader = reader

    def read_command(self):
        """Read one command line and parse it.

        ``!!`` repeats the previous command.

        Returns:
            tuple[str, list[str]] | None: Canonical command name and its
            arguments, or None for a blank line.

        Raises:
            InputError: If the command is unknown.
            EOFError: If input is closed.
        """
        line = self._reader(PROMPT).strip()
        if line == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            line = self.history[-1]
            print(f"Repeating: {line}")
        if not line:
            return None
        self._remember(line)
        tokens = line.split()
        word = tokens[0].lower()
        if word not in COMMAND_ALIASES:
            raise InputError(
                f"unknown command '{word}'. Type 'help' for the command list.")
        return COMMAND_ALIASES[word], tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens (list[str]): ``[restaurant_x, restaurant_y, customer_x,
                customer_y]`` as strings.

        Returns:
            list[int]: Validated integers.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError("expected four integers: restaurant_x "
                             "restaurant_y customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError as exc:
                raise InputError(f"'{token}' is not an integer") from exc
            if not cfg.MIN_COORD <= value <= cfg.MAX_COORD:
                raise InputError(
                    f"{value} is outside the allowed range "
                    f"{cfg.MIN_COORD}-{cfg.MAX_COORD}")
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Prompt repeatedly until valid coordinates or cancellation.

        Returns:
            list[int] | None: Coordinates, or None if the user cancels with a
            blank line.
        """
        print("Enter restaurant_x restaurant_y customer_x customer_y "
              f"({cfg.MIN_COORD}-{cfg.MAX_COORD}); blank line to cancel.")
        while True:
            line = self._reader("coords> ").strip()
            if not line:
                return None
            try:
                return self.parse_coordinates(line.split())
            except InputError as exc:
                print(f"Input error: {exc}. Try again.")

    def parse_tick_count(self, tokens):
        """Parse the optional tick count argument for the ``tick`` command.

        Args:
            tokens (list[str]): Command arguments.

        Returns:
            int: Number of ticks (default 1).

        Raises:
            InputError: If the value is not a positive integer within limits.
        """
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError as exc:
            raise InputError(f"'{tokens[0]}' is not an integer") from exc
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise InputError(
                f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        return count

    def _remember(self, line):
        """Store a command in history and in readline if available.

        Args:
            line (str): Command line text.
        """
        self.history.append(line)
        if len(self.history) > 500:
            del self.history[:-500]
        if readline is not None:
            try:
                readline.add_history(line)
            except Exception:  # pragma: no cover - platform specific
                LOGGER.debug("readline history unavailable")
