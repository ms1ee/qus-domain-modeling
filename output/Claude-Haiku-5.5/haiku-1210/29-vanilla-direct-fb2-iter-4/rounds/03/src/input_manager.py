"""Command parsing, shortcut resolution, history and input validation."""

from typing import List, Tuple

COORD_MIN = 0
COORD_MAX = 800

COMMANDS = {
    "start", "status", "orders", "riders", "map", "tick",
    "save", "history", "help", "quit", "exit",
}

SHORTCUTS = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "y": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
}

HELP_TEXT = """\
Commands (each command advances the simulation by one tick):
  start [rx ry cx cy]  Create an order. Restaurant then customer, 0-800.
                       Without arguments you will be prompted. (alias: n)
  status               Funds, riders, their state and order lists. (alias: s)
  orders               All orders with time, distance and rider. (alias: o)
  riders               Every rider status change log entry. (alias: r)
  map                  ASCII map with riders and active orders. (alias: m)
  tick [n]             Advance the simulation n extra ticks. (alias: t)
  save [path]          Save a JSON state snapshot. (alias: w)
  history              Show command history. (alias: y)
  help                 Show this help. (alias: h, ?)
  quit / exit          Leave the program. (alias: q)
Shortcuts: '!!' repeats the last command, '!n' repeats history entry n.
An empty line just advances one tick.
"""


class InputManager:
    """Reads, parses and validates user commands."""

    MAX_HISTORY = 100

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.history: List[str] = []

    @staticmethod
    def read_line(prompt: str = "> ") -> str:
        """Read one line of input, treating EOF or Ctrl+C as ``quit``.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            The raw line entered by the user.
        """
        try:
            return input(prompt)
        except EOFError:
            return "quit"
        except KeyboardInterrupt:
            print()
            return "quit"

    def resolve(self, line: str) -> Tuple[str, List[str]]:
        """Translate a raw line into ``(command, arguments)``.

        Handles shortcut keys, ``!!`` and ``!n`` history recall.

        Args:
            line: Raw user input.

        Returns:
            Canonical command name and its argument tokens.

        Raises:
            ValueError: If the command is unknown or history is invalid.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        head = tokens[0].lower()
        args = tokens[1:]
        if head == "!!":
            if not self.history:
                raise ValueError("No previous command in history.")
            return self.resolve(self.history[-1])
        if head.startswith("!") and head[1:].isdigit():
            index = int(head[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"History entry {index} does not exist.")
            return self.resolve(self.history[index - 1])
        command = SHORTCUTS.get(head, head)
        if command not in COMMANDS:
            raise ValueError(
                f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
        return command, args

    def remember(self, line: str) -> None:
        """Store a command line in the history (recall lines are skipped)."""
        text = line.strip()
        if not text or text.startswith("!"):
            return
        self.history.append(text)
        if len(self.history) > self.MAX_HISTORY:
            del self.history[0]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Parse and validate ``[rx, ry, cx, cy]`` coordinates.

        Commas, brackets and spaces are accepted as separators.

        Args:
            tokens: Argument tokens entered by the user.

        Returns:
            Four integers in the range 0-800.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        text = " ".join(tokens)
        for ch in ",[]":
            text = text.replace(ch, " ")
        parts = text.split()
        if len(parts) != 4:
            raise ValueError(
                "Expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        values = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer.") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"Coordinate {value} is out of range "
                    f"{COORD_MIN}-{COORD_MAX}.")
            values.append(value)
        return values
