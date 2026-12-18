"""Command parsing, shortcut resolution, history and input validation."""

import settings


class InputError(Exception):
    """Raised for malformed or out-of-range user input."""


SHORTCUTS = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "c": "check",
    "v": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputManager:
    """Reads, validates and parses user commands.

    Supports single-letter shortcuts, ``!!`` (repeat last command),
    ``!n`` (repeat history entry n) and readline-based history when available.
    """

    def __init__(self, input_func=None):
        """Create the manager.

        Args:
            input_func: optional replacement for ``input`` (useful for scripting).
        """
        self._input = input_func or input
        self.history = []
        self._enable_readline()

    @staticmethod
    def _enable_readline():
        """Enable arrow-key history editing when the readline module exists."""
        try:
            import readline  # noqa: F401  (imported for its side effects)
            readline.set_history_length(settings.HISTORY_SIZE)
        except ImportError:
            pass

    def read_line(self, prompt="dispatch> "):
        """Read one raw line from the user.

        Args:
            prompt: prompt text.

        Returns:
            str: the stripped line.

        Raises:
            EOFError: when input is closed.
        """
        return self._input(prompt).strip()

    def parse(self, text):
        """Resolve history references and shortcuts, then split into command and arguments.

        Args:
            text: raw command line.

        Returns:
            tuple[str, list[str]]: canonical command name and argument tokens.

        Raises:
            InputError: if a history reference cannot be resolved.
        """
        text = text.strip()
        if text == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise InputError("history entry %d does not exist" % index)
            text = self.history[index - 1]

        self.history.append(text)
        if len(self.history) > settings.HISTORY_SIZE:
            del self.history[0]

        parts = text.split()
        command = parts[0].lower()
        command = SHORTCUTS.get(command, command)
        return command, parts[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates: restaurant x/y then customer x/y.

        Commas and spaces may both separate values.

        Args:
            tokens: list of string tokens.

        Returns:
            list[int]: the four validated coordinates.

        Raises:
            InputError: if the count, type or range is wrong.
        """
        normalized = " ".join(tokens).replace(",", " ").split()
        if len(normalized) != 4:
            raise InputError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y "
                "(got %d)" % len(normalized)
            )
        values = []
        names = ("restaurant x", "restaurant y", "customer x", "customer y")
        for token, name in zip(normalized, names):
            try:
                value = int(token)
            except ValueError as exc:
                raise InputError("%s must be an integer, got '%s'" % (name, token)) from exc
            if not 0 <= value <= settings.MAP_SIZE:
                raise InputError(
                    "%s must be within 0-%d, got %d" % (name, settings.MAP_SIZE, value)
                )
            values.append(value)
        return values

    def prompt_coordinates(self):
        """Prompt repeatedly until four valid coordinates or cancellation.

        Returns:
            list[int] or None: the coordinates, or None if the user cancelled
            with an empty line.
        """
        while True:
            text = self.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y (empty to cancel): "
            )
            if not text:
                return None
            try:
                return self.parse_coordinates(text.split())
            except InputError as exc:
                print("Input error: %s" % exc)

    def parse_count(self, tokens, default=1):
        """Parse an optional positive count argument.

        Args:
            tokens: argument tokens.
            default: value used when no token is supplied.

        Returns:
            int: the count, between 1 and MAX_TICKS_PER_COMMAND.

        Raises:
            InputError: for non-integer or out-of-range values.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError as exc:
            raise InputError("count must be an integer, got '%s'" % tokens[0]) from exc
        if not 1 <= value <= settings.MAX_TICKS_PER_COMMAND:
            raise InputError("count must be between 1 and %d" % settings.MAX_TICKS_PER_COMMAND)
        return value
