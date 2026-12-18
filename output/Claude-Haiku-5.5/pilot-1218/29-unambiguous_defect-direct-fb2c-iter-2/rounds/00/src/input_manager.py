"""Command parsing, input validation and command history."""

import re
from typing import Callable, List, Optional, Sequence, Tuple

MAP_MIN = 0
MAP_MAX = 800

COMMAND_NAMES = {
    "start", "status", "orders", "riders", "map",
    "tick", "save", "history", "help", "quit",
}

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "exit": "quit",
    "hist": "history",
}

COMMAND_HELP = {
    "start": "start [rx ry cx cy]  - submit an order (restaurant then customer, 0-800)",
    "status": "status              - system funds, riders, states and order lists",
    "orders": "orders              - details of all orders",
    "riders": "riders              - status change log of every rider",
    "map": "map                 - ASCII map with riders, orders and routes",
    "tick": "tick [n]            - advance simulated time by n ticks (default 1)",
    "save": "save [file]          - save JSON state (default dispatch_state.json)",
    "history": "history             - commands entered in this session",
    "help": "help                - show this help",
    "quit": "quit / exit         - leave the program",
}


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


def _setup_readline() -> bool:
    """Enable line editing and up/down history when readline is available."""
    try:
        import readline  # noqa: F401  (imported for its side effects)
    except ImportError:
        return False
    return True


class InputManager:
    """Reads, parses and validates user commands."""

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        """Create the input handler.

        Args:
            input_func: Function used to read a line (injectable for tests).
        """
        self._input = input_func
        self.history: List[str] = []
        self.line_editing = _setup_readline()

    def read_line(self, prompt: str = "> ") -> str:
        """Read one stripped line and record it in the history.

        Raises:
            EOFError: When input is closed.
        """
        line = self._input(prompt).strip()
        if line:
            self.history.append(line)
        return line

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a raw line into a canonical command name and arguments.

        Raises:
            InputError: If the command is unknown or the line is empty.
        """
        parts = line.split()
        if not parts:
            raise InputError("empty command")
        raw = parts[0].lower()
        name = COMMAND_ALIASES.get(raw, raw)
        if name not in COMMAND_NAMES:
            raise InputError(f"unknown command '{parts[0]}'. Type 'help' for the command list.")
        return name, parts[1:]

    @staticmethod
    def split_order_text(text: str) -> List[str]:
        """Split free text such as ``'10 20, 300 400'`` into tokens."""
        return [token for token in re.split(r"[\s,]+", text.strip()) if token]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four tokens as integer coordinates in the range 0-800.

        Raises:
            InputError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise InputError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x customer_y), got {len(tokens)}"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not MAP_MIN <= value <= MAP_MAX:
                raise InputError(f"coordinate {value} is outside the range {MAP_MIN}-{MAP_MAX}")
            values.append(value)
        return values

    @staticmethod
    def parse_count(tokens: Sequence[str], default: int, maximum: int) -> int:
        """Parse an optional positive integer argument.

        Raises:
            InputError: If the argument is not an integer in ``1..maximum``.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= value <= maximum:
            raise InputError(f"value must be between 1 and {maximum}")
        return value

    def history_entries(self) -> List[str]:
        """Return the commands entered so far in this session."""
        return list(self.history)
