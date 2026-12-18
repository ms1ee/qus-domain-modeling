"""Command parsing, shortcut resolution and coordinate validation."""

from typing import List, Tuple

MIN_COORD = 0
MAX_COORD = 800
COORD_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
PROMPT_TEXT = "Enter restaurant_x restaurant_y customer_x customer_y (0-800): "

SHORTCUTS = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
    "hist": "history",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800). Prompts if omitted.
  status               Show funds, riders and their orders.
  orders               Show all orders.
  riders               Show every rider status change.
  map                  Show the ASCII city map.
  tick [n]             Advance the simulation by n ticks (default 1).
  save [file]          Save state to a JSON file (default dispatch_state.json).
  history              Show command history.
  !!                   Repeat the previous command.
  help / ?             Show this help.
  quit / exit          Leave the program.
Shortcuts: n=start s=status o=orders r=riders m=map t=tick h=help q=quit x=exit"""


class InputManager:
    """Reads, records and validates user commands.

    Attributes:
        command_history: Every non-empty command entered, in order.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.command_history: List[str] = []

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read one line of input and record it in the history.

        Args:
            prompt: Prompt shown to the user.

        Returns:
            Stripped input line. Returns "quit" on end-of-file.
        """
        try:
            raw = input(prompt)
        except EOFError:
            return "quit"
        raw = raw.strip()
        if raw:
            self.command_history.append(raw)
        return raw

    def resolve(self, raw: str) -> Tuple[str, List[str]]:
        """Split a raw command line into a canonical command and arguments.

        Args:
            raw: Raw command text.

        Returns:
            Tuple (command, args).

        Raises:
            ValueError: If the command is empty or no previous command exists.
        """
        text = raw.strip()
        if text == "!!":
            previous = [c for c in self.command_history[:-1] if c != "!!"]
            if not previous:
                raise ValueError("There is no previous command to repeat.")
            text = previous[-1]
        parts = text.split()
        if not parts:
            raise ValueError("Empty command. Type 'help' for the command list.")
        command = parts[0].lower()
        command = SHORTCUTS.get(command, command)
        return command, parts[1:]

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Accepts spaces or commas as separators.

        Args:
            tokens: Argument tokens following the start command.

        Returns:
            List [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        parts: List[str] = []
        for token in tokens:
            parts.extend(piece for piece in token.replace(",", " ").split() if piece)
        if len(parts) != 4:
            raise ValueError(
                f"Expected 4 integers ({', '.join(COORD_NAMES)}), got {len(parts)}."
            )
        values: List[int] = []
        for name, token in zip(COORD_NAMES, parts):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer ({name}).")
            if not MIN_COORD <= value <= MAX_COORD:
                raise ValueError(
                    f"{name} = {value} is out of range {MIN_COORD}-{MAX_COORD}."
                )
            values.append(value)
        return values

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask the user for four coordinates.

        Returns:
            Validated list of four integers.

        Raises:
            ValueError: If the entered values are invalid.
        """
        try:
            line = input(PROMPT_TEXT)
        except EOFError:
            raise ValueError("Input ended before coordinates were entered.")
        return self.parse_coordinates([line])
