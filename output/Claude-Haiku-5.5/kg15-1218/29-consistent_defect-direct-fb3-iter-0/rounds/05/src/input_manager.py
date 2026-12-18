"""Command parsing, shortcut resolution, history and input validation."""

import logging

from order_model import COORDINATE_LABELS, validate_coordinate, validate_coordinates

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "n": "start",
    "new": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "?": "help",
    "h": "help",
    "q": "quit",
    "x": "exit",
    "hist": "history",
}


class InputManager:
    """Parses user commands and keeps a command history.

    Shortcuts: ``!!`` repeats the last command, ``!N`` repeats history item N.
    """

    MAX_HISTORY = 100

    def __init__(self):
        """Create an input manager with an empty history."""
        self.history = []

    def resolve(self, raw):
        """Expand history shortcuts and record the command.

        Args:
            raw: Raw text typed by the user.

        Returns:
            str | None: The command text to execute, or None for blank input.

        Raises:
            ValueError: If a history shortcut refers to a missing entry.
        """
        text = raw.strip()
        if not text:
            return None
        if text == "!!":
            if not self.history:
                raise ValueError("no command in history to repeat")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"no history entry #{index}")
            text = self.history[index - 1]
        self.history.append(text)
        if len(self.history) > self.MAX_HISTORY:
            del self.history[0]
        return text

    def parse(self, text):
        """Split a command line into a normalised command and arguments.

        Args:
            text: Command text.

        Returns:
            tuple[str, list[str]]: ``(command, args)``.
        """
        parts = text.split()
        command = parts[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, parts[1:]

    def parse_coordinates(self, tokens):
        """Validate four coordinate tokens.

        Args:
            tokens: Sequence of four values.

        Returns:
            tuple[int, int, int, int]: Validated coordinates.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        return validate_coordinates(tokens)

    def prompt_coordinates(self, input_func, output=print):
        """Interactively ask for the four order coordinates.

        Invalid entries are reported and re-requested. Entering an empty line
        cancels the prompt.

        Args:
            input_func: Callable used to read a line (``input`` by default).
            output: Callable used to print messages.

        Returns:
            tuple[int, int, int, int] | None: Validated coordinates, or None
            when the user cancels.
        """
        values = []
        for label in COORDINATE_LABELS:
            while True:
                raw = input_func(f"  {label} (0-1000, empty to cancel): ").strip()
                if not raw:
                    output("Order input cancelled.")
                    return None
                try:
                    values.append(validate_coordinate(raw, label))
                    break
                except ValueError as exc:
                    output(f"Invalid input: {exc}. Please try again.")
        return tuple(values)
