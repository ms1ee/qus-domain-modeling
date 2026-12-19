"""Command parsing, shortcut resolution and input validation."""

import re
from typing import Callable, List, Optional, Tuple

import config

COMMAND_NAMES = (
    "start",
    "status",
    "orders",
    "riders",
    "map",
    "tick",
    "run",
    "save",
    "history",
    "help",
    "quit",
)

SHORTCUTS = {
    "s": "start",
    "t": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "k": "tick",
    "u": "run",
    "v": "save",
    "h": "history",
    "?": "help",
    "q": "quit",
    "exit": "quit",
}

COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


class InputManager:
    """Reads, validates and records user commands.

    Shortcut keys (for example ``s`` for ``start``) and the ``!!`` repeat
    shortcut are supported. Every accepted command line is kept in
    :attr:`command_history`.
    """

    def __init__(self, reader: Optional[Callable[[str], str]] = None) -> None:
        """Create an input manager.

        Args:
            reader: Function used to read a line (defaults to ``input``); allows
                scripted input in tests.
        """
        self.command_history: List[str] = []
        self._reader = reader if reader is not None else input

    def read_line(self, prompt: str) -> str:
        """Read one line of user input, stripped of surrounding whitespace.

        Raises:
            EOFError: If the input stream is closed.
        """
        return self._reader(prompt).strip()

    def resolve(self, line: str) -> Tuple[str, List[str]]:
        """Turn a raw input line into a command name and argument tokens.

        Args:
            line: Raw input text.

        Returns:
            Tuple ``(command_name, arguments)``.

        Raises:
            ValueError: If the line is empty, the repeat shortcut has no
                history, or the command is unknown.
        """
        text = line.strip()
        if not text:
            raise ValueError("empty command")
        if text == "!!":
            if not self.command_history:
                raise ValueError("no previous command to repeat")
            text = self.command_history[-1]
        tokens = re.split(r"[\s,]+", text)
        word = tokens[0].lower()
        name = SHORTCUTS.get(word, word)
        if name not in COMMAND_NAMES:
            raise ValueError(f"unknown command '{tokens[0]}'. Type 'help' for the command list.")
        self._remember(text)
        return name, [t for t in tokens[1:] if t]

    def _remember(self, text: str) -> None:
        """Append a command to the history, trimming it to the configured size."""
        self.command_history.append(text)
        if len(self.command_history) > config.MAX_HISTORY:
            del self.command_history[0]

    def read_order_coordinates(self, tokens: List[str]) -> List[int]:
        """Return the four order coordinates from arguments or an interactive prompt.

        Args:
            tokens: Arguments following the ``start`` command.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
        """
        if not tokens:
            text = self.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y (0-800): "
            )
            tokens = [t for t in re.split(r"[\s,]+", text) if t]
        return self.parse_coordinates(tokens)

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Textual coordinate values.

        Returns:
            The four integers.

        Raises:
            ValueError: On wrong count, non-integer input or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integer coordinates (restaurant x y, customer x y), got {len(tokens)}"
            )
        values: List[int] = []
        for label, token in zip(COORDINATE_LABELS, tokens):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"{label} must be an integer, got '{token}'") from None
            if not 0 <= value <= config.MAP_SIZE:
                raise ValueError(
                    f"{label} must be between 0 and {config.MAP_SIZE}, got {value}"
                )
            values.append(value)
        return values

    @staticmethod
    def parse_tick_count(tokens: List[str]) -> int:
        """Parse the optional repeat count of the ``tick`` command.

        Args:
            tokens: Arguments following ``tick``.

        Returns:
            The number of ticks to run (default 1).

        Raises:
            ValueError: If the count is not an integer in range.
        """
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise ValueError(f"tick count must be an integer, got '{tokens[0]}'") from None
        if not 1 <= count <= config.MAX_TICKS_PER_TICK_COMMAND:
            raise ValueError(
                f"tick count must be between 1 and {config.MAX_TICKS_PER_TICK_COMMAND}"
            )
        return count
