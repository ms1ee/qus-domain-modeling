"""Command parsing, input validation and command history."""

from typing import List, Tuple


class InputError(ValueError):
    """Raised when user input is invalid."""


class InputManager:
    """Reads lines, expands shortcuts, keeps history and validates input.

    Shortcuts: ``!!`` repeats the last command, ``!n`` repeats command n
    from the history (1-based). Command aliases: a=start, st=status,
    o=orders, r=riders, m=map, t=tick, h=history, ?=help, q/x=quit/exit.
    """

    MIN_COORD = 0
    MAX_COORD = 1000
    ALIASES = {
        "a": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "h": "history",
        "?": "help",
        "q": "quit",
        "x": "exit",
        "s": "save",
    }

    def __init__(self, max_history: int = 100) -> None:
        self.history: List[str] = []
        self._max_history = max_history

    def read_line(self, prompt: str = "> ") -> str:
        """Read one line from standard input, expanding history shortcuts.

        Args:
            prompt: Prompt text.

        Returns:
            The expanded, stripped command line (may be empty).

        Raises:
            InputError: If a history shortcut cannot be resolved.
            EOFError: If input is closed.
        """
        raw = input(prompt).strip()
        line = self._expand_history(raw)
        if line:
            self.history.append(line)
            if len(self.history) > self._max_history:
                del self.history[0]
        return line

    def _expand_history(self, raw: str) -> str:
        """Resolve ``!!`` and ``!n`` shortcuts.

        Args:
            raw: The raw input text.

        Returns:
            The expanded command text.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        if raw == "!!":
            if not self.history:
                raise InputError("no previous command in history")
            return self.history[-1]
        if raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"history entry {index} does not exist")
            return self.history[index - 1]
        return raw

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into the command name and arguments.

        Args:
            line: The command line.

        Returns:
            Tuple of (command name in lower case, argument tokens).

        Raises:
            InputError: If the line is empty.
        """
        parts = line.split()
        if not parts:
            raise InputError("empty command")
        name = parts[0].lower()
        return self.ALIASES.get(name, name), parts[1:]

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-1000.

        Args:
            tokens: Four string tokens
                ``restaurant_x restaurant_y customer_x customer_y``.

        Returns:
            The four coordinates as integers.

        Raises:
            InputError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected 4 coordinates: restaurant_x restaurant_y customer_x customer_y"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not self.MIN_COORD <= value <= self.MAX_COORD:
                raise InputError(
                    f"coordinate {value} is out of range {self.MIN_COORD}-{self.MAX_COORD}"
                )
            values.append(value)
        return values

    def show_history(self) -> str:
        """Return the command history as numbered text."""
        if not self.history:
            return "History is empty."
        return "\n".join(f"{i:>3}: {cmd}" for i, cmd in enumerate(self.history, start=1))
