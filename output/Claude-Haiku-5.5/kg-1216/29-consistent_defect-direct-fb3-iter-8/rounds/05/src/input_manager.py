"""Command parsing, input validation, shortcuts, and command history."""

from typing import Callable, List, Tuple

from config import INPUT_MAX, INPUT_MIN

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "l": "load",
    "h": "help",
    "?": "help",
    "exit": "quit",
    "q": "quit",
}

KNOWN_COMMANDS = (
    "start", "status", "orders", "riders", "map", "tick",
    "save", "load", "history", "help", "quit",
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-1000); prompts if omitted
  status (st)          Show funds, riders, and their orders
  orders (o)           Show details for all orders
  riders (r)           Show every recorded rider status change
  map (m)              Show the ASCII map with riders and active orders
  tick (t) [n]         Advance the simulation by n ticks (default 1)
  save (w) [file]      Save state to a JSON file
  load (l) [file]      Load state from a JSON file
  history              Show command history
  help (h, ?)          Show this help
  quit (q, exit)       Exit the program
Shortcuts: !! repeats the last command, !n repeats history entry n."""


class InputManager:
    """Reads, resolves, and validates user commands.

    Attributes:
        history: Commands entered so far (resolved form).
    """

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create an input manager using ``reader`` to fetch lines."""
        self._reader = reader
        self.history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one raw line from the user."""
        return self._reader(prompt)

    def resolve(self, line: str) -> str:
        """Resolve history shortcuts (``!!``, ``!n``) and record the command.

        Args:
            line: Raw user input.

        Returns:
            The command text to execute (may be empty).

        Raises:
            ValueError: If a history shortcut refers to a missing entry.
        """
        text = line.strip()
        if text == "!!":
            if not self.history:
                raise ValueError("no command in history to repeat")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"history entry {index} does not exist")
            text = self.history[index - 1]
        if text:
            self.history.append(text)
        return text

    def parse_command(self, text: str) -> Tuple[str, List[str]]:
        """Split a command line into the command name and its arguments.

        Returns:
            ``(command, args)``; command is empty for blank lines.
        """
        tokens = text.split()
        if not tokens:
            return "", []
        command = tokens[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, tokens[1:]

    def parse_coordinates(self, text: str) -> List[int]:
        """Parse and validate four integer coordinates.

        Commas and spaces are both accepted as separators.

        Args:
            text: User text such as ``"100 200 300 400"``.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: With a descriptive message if the input is invalid.
        """
        tokens = text.replace(",", " ").split()
        if len(tokens) != 4:
            raise ValueError(f"expected 4 integers (restaurant x y, customer x y), got {len(tokens)}")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError as exc:
                raise ValueError(f"'{token}' is not an integer") from exc
            if not INPUT_MIN <= value <= INPUT_MAX:
                raise ValueError(f"'{token}' is out of range {INPUT_MIN}-{INPUT_MAX}")
            values.append(value)
        return values

    def parse_int(self, args: List[str], default: int) -> int:
        """Parse an optional single integer argument.

        Raises:
            ValueError: If the argument exists but is not an integer.
        """
        if not args:
            return default
        try:
            return int(args[0])
        except ValueError as exc:
            raise ValueError(f"'{args[0]}' is not an integer") from exc
