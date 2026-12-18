"""Command parsing, shortcut handling, history and input validation."""

from typing import List, Optional, Callable, Tuple

COORD_MIN = 0
COORD_MAX = 1000
COORD_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "check": "check", "c": "check",
    "save": "save",
    "load": "load",
    "history": "history", "hi": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputError(ValueError):
    """Raised when user input cannot be parsed or validated."""


class InputManager:
    """Reads and validates user commands.

    Shortcuts: 's' start, 'st' status, 'o' orders, 'r' riders, 'm' map,
    't' tick, 'c' check, 'hi' history, 'h' help, 'q' quit.
    History: '!!' repeats the last command, '!n' repeats command number n.
    """

    def __init__(self, reader: Optional[Callable[[str], str]] = None) -> None:
        """Create the manager.

        Args:
            reader: Function used to read a line of input (defaults to input).
        """
        self._reader = reader or input
        self.history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one raw line from the user.

        Raises:
            EOFError: When input is closed.
        """
        return self._reader(prompt)

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Parse a raw input line into a canonical command and arguments.

        Args:
            line: Raw text entered by the user.

        Returns:
            Tuple (command, arguments). The command is an empty string for a
            blank line.

        Raises:
            InputError: For unknown commands or invalid history references.
        """
        text = line.strip()
        if not text:
            return "", []
        if text == "!!":
            if not self.history:
                raise InputError("no previous command in history")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if index < 1 or index > len(self.history):
                raise InputError(f"history entry {index} does not exist")
            text = self.history[index - 1]

        parts = text.split()
        name = parts[0].lower()
        if name not in COMMAND_ALIASES:
            raise InputError(f"unknown command '{parts[0]}'. Type 'help' for a list of commands")
        self.history.append(text)
        return COMMAND_ALIASES[name], parts[1:]

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-1000.

        Args:
            tokens: Four string tokens.

        Returns:
            The four coordinates as integers.

        Raises:
            InputError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise InputError("expected 4 coordinates: restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for label, token in zip(COORD_LABELS, tokens):
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"{label} '{token}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(f"{label} {value} is outside the range {COORD_MIN}-{COORD_MAX}")
            values.append(value)
        return values

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Ask the user for four coordinates until valid input or cancellation.

        Returns:
            The validated coordinates, or None if the user pressed Enter.
        """
        print("Enter: restaurant_x restaurant_y customer_x customer_y (0-1000)."
              " Press Enter on an empty line to cancel.")
        while True:
            line = self.read_line("coordinates> ").strip()
            if not line:
                return None
            try:
                return self.parse_coordinates(line.split())
            except InputError as exc:
                print(f"Error: {exc}. Please try again.")
