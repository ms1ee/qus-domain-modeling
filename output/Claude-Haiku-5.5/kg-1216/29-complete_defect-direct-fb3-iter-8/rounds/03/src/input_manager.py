"""Command parsing, shortcut expansion and input validation."""

import logging
import re

from path_planner import PathPlanner

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    pass

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "history": "history", "hist": "history",
    "help": "help", "?": "help", "h": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputManager:
    """Reads, expands, records and parses user commands."""

    def __init__(self, history_limit: int = 200):
        """Create an input manager with an empty command history.

        Args:
            history_limit: Maximum number of remembered commands.
        """
        self._history = []
        self._limit = history_limit

    @property
    def history(self) -> list:
        """Return a copy of the recorded command history."""
        return list(self._history)

    def read_line(self, prompt: str) -> str:
        """Read one line from standard input, stripped of whitespace.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped input line.

        Raises:
            EOFError: When input is closed.
        """
        return input(prompt).strip()

    def record(self, line: str) -> None:
        """Remember a command for later recall.

        Args:
            line: Command text.
        """
        if not line:
            return
        self._history.append(line)
        if len(self._history) > self._limit:
            del self._history[0]

    def expand(self, line: str) -> str:
        """Expand history shortcuts ``!!`` and ``!n``.

        Args:
            line: Raw input line.

        Returns:
            The command to execute.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        text = line.strip()
        if text == "!!":
            if not self._history:
                raise ValueError("no previous command to repeat")
            return self._history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self._history):
                raise ValueError(f"no history entry number {index}")
            return self._history[index - 1]
        return text

    @staticmethod
    def parse(line: str) -> tuple:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Command line text.

        Returns:
            Tuple ``(command, args)``; command is None for an empty line.

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return None, []
        word = tokens[0].lower()
        command = COMMAND_ALIASES.get(word)
        if command is None:
            raise ValueError(f"unknown command '{word}'; type 'help'")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens) -> list:
        """Parse four integer coordinates from tokens.

        Accepts spaces, commas and square brackets as separators, so both
        ``100 200 300 400`` and ``[100, 200, 300, 400]`` are valid.

        Args:
            tokens: Iterable of string tokens.

        Returns:
            List of four integers in the order
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        text = " ".join(tokens)
        parts = [p for p in re.split(r"[\s,\[\]]+", text) if p]
        if len(parts) != 4:
            raise ValueError("expected four integers: restaurant_x "
                             "restaurant_y customer_x customer_y")
        values = []
        for part in parts:
            try:
                number = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
            values.append(PathPlanner.validate_coordinate(number))
        return values

    def history_text(self) -> str:
        """Return the numbered command history as text.

        Returns:
            Multi-line history listing.
        """
        if not self._history:
            return "History is empty."
        return "\n".join(f"{i:>4}  {cmd}"
                         for i, cmd in enumerate(self._history, start=1))
