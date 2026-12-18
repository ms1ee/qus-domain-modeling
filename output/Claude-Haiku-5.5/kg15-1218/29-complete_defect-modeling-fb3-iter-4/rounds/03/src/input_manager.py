"""Command parsing, shortcut resolution, history and input validation."""

from typing import List, Optional, Tuple

import grid

COMMAND_ALIASES = {
    "start": "start",
    "s": "start",
    "st": "start",
    "status": "status",
    "stat": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "run": "run",
    "save": "save",
    "help": "help",
    "h": "help",
    "?": "help",
    "history": "history",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
    "x": "quit",
}

COORDINATE_LABELS = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
MAX_HISTORY = 100


class InputManager:
    """Reads, resolves and validates user commands."""

    def __init__(self) -> None:
        """Create an input manager with an empty command history."""
        self.command_history: List[str] = []

    @staticmethod
    def read_line(prompt: str) -> str:
        """Read one raw line from standard input.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped input line.

        Raises:
            EOFError: When input is closed.
        """
        return input(prompt).strip()

    def resolve(self, line: str) -> str:
        """Expand history references such as ``!!`` or ``!3``.

        Args:
            line: Raw user input.

        Returns:
            The command to execute.

        Raises:
            ValueError: If the history reference is invalid.
        """
        if not line.startswith("!"):
            return line
        if line == "!!":
            if not self.command_history:
                raise ValueError("no previous command in history")
            return self.command_history[-1]
        if line[1:].isdigit():
            index = int(line[1:])
            if 1 <= index <= len(self.command_history):
                return self.command_history[index - 1]
            raise ValueError(f"history entry {index} does not exist")
        raise ValueError(f"unknown history reference '{line}'")

    def record(self, line: str) -> None:
        """Store a command in the history, keeping at most ``MAX_HISTORY`` items.

        Args:
            line: Executed command text.
        """
        if not line:
            return
        self.command_history.append(line)
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[0]

    @staticmethod
    def parse(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Command text, e.g. ``"start 100 200 300 400"``.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            ValueError: If the command is empty or unknown.
        """
        tokens = line.split()
        if not tokens:
            raise ValueError("empty command")
        command = COMMAND_ALIASES.get(tokens[0].lower())
        if command is None:
            raise ValueError(f"unknown command '{tokens[0]}' (type 'help' for the command list)")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(args: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            args: Tokens in the order restaurant_x, restaurant_y, customer_x, customer_y.

        Returns:
            The four validated integers.

        Raises:
            ValueError: With a user-friendly message on any format or range error.
        """
        if len(args) != 4:
            raise ValueError(
                f"expected 4 integers ({' '.join(COORDINATE_LABELS)}), got {len(args)}"
            )
        values: List[int] = []
        for label, token in zip(COORDINATE_LABELS, args):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"{label} must be an integer, got '{token}'") from None
            if not grid.is_valid_coordinate(value):
                raise ValueError(f"{label} = {value} is outside the allowed range 0-{grid.MAP_SIZE}")
            values.append(value)
        return values

    @staticmethod
    def parse_tick_count(args: List[str], default: int = 1, maximum: int = 10000) -> int:
        """Parse the optional tick count for the ``tick`` command.

        Args:
            args: Remaining command tokens.
            default: Value used when no argument is given.
            maximum: Upper bound for safety.

        Returns:
            A tick count between 1 and ``maximum``.

        Raises:
            ValueError: If the argument is not a positive integer in range.
        """
        if not args:
            return default
        try:
            count = int(args[0])
        except ValueError:
            raise ValueError(f"tick count must be an integer, got '{args[0]}'") from None
        if not 1 <= count <= maximum:
            raise ValueError(f"tick count must be between 1 and {maximum}")
        return count

    @staticmethod
    def help_text() -> str:
        """Return the command reference shown by the ``help`` command."""
        return "\n".join(
            [
                "Commands:",
                "  start rx ry cx cy  - create an order (restaurant then customer, 0-800)",
                "  status  (s)        - funds, time, riders and their orders",
                "  orders  (o)        - details of all orders",
                "  riders  (r)        - status-change log of all riders",
                "  map     (m)        - ASCII map of riders, restaurants, customers, streets",
                "  tick [n] (t)       - advance the simulation by n ticks (default 1)",
                "  run                - advance until all orders are delivered",
                "  save               - save state to the JSON state file",
                "  history            - list previous commands",
                "  !! / !n            - repeat the last / n-th command",
                "  help (h, ?)        - show this help",
                "  quit (q, exit, x)  - exit the program",
            ]
        )
