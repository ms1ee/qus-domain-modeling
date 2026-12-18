"""Command parsing, shortcut handling, history and input validation."""

from typing import Callable, List, Optional, Tuple

from order import INPUT_MAX, INPUT_MIN

PROMPT = "dispatch> "
MAX_HISTORY = 100

COMMANDS = {"start", "status", "orders", "riders", "map", "tick", "run",
            "save", "history", "help", "quit", "exit"}

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "q": "quit",
    "x": "exit",
    "h": "help",
    "?": "help",
    "hist": "history",
}


class InputManager:
    """Reads user input, resolves aliases/history and validates arguments."""

    def __init__(self, input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print) -> None:
        """Create the manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
            output_func: Function used to write messages.
        """
        self._input = input_func
        self._output = output_func
        self.history: List[str] = []

    def read_line(self) -> str:
        """Read one raw command line.

        Returns:
            The stripped line (may be empty).

        Raises:
            EOFError: When the input stream ends.
        """
        return self._input(PROMPT).strip()

    def resolve(self, line: str) -> Tuple[str, List[str]]:
        """Resolve a raw line into a command name and arguments.

        Supports ``!!`` (repeat last), ``!n`` (repeat history entry n) and
        single-letter shortcuts from ``ALIASES``.

        Args:
            line: Raw input text.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            ValueError: If the command is empty, unknown or refers to a
                missing history entry.
        """
        text = line.strip()
        if text == "!!":
            if not self.history:
                raise ValueError("no previous command to repeat")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"no command #{index} in history")
            text = self.history[index - 1]

        tokens = text.split()
        if not tokens:
            raise ValueError("empty command")
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        if name not in COMMANDS:
            raise ValueError(f"unknown command '{tokens[0]}'; type 'help' for commands")

        self.history.append(text)
        if len(self.history) > MAX_HISTORY:
            del self.history[:-MAX_HISTORY]
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Parse four coordinate tokens into integers.

        Args:
            tokens: Text tokens, expected to be four integers.

        Returns:
            List of four integers.

        Raises:
            ValueError: If the count is wrong, a token is not an integer,
                or a value is outside 0-1000.
        """
        if len(tokens) != 4:
            raise ValueError(f"expected 4 integers, got {len(tokens)}")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not INPUT_MIN <= value <= INPUT_MAX:
                raise ValueError(f"{value} is outside the range {INPUT_MIN}-{INPUT_MAX}")
            values.append(value)
        return values

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for four coordinates until valid or cancelled.

        Returns:
            Four integers, or None if the user pressed Enter on an empty line.
        """
        self._output("Enter restaurant_x restaurant_y customer_x customer_y "
                     "(0-1000), or press Enter to cancel.")
        while True:
            raw = self._input("coords> ").strip()
            if not raw:
                return None
            try:
                return self.parse_coordinates(raw.split())
            except ValueError as exc:
                self._output(f"Invalid input: {exc}. Try again or press Enter to cancel.")
