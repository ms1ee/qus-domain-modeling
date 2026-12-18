"""Command parsing, validation and command history.

Supported commands (shortcut in brackets):
    start [rx ry cx cy]  (n)  create an order and dispatch it
    status               (s)  funds, tick and rider snapshot
    orders               (o)  details of all orders
    riders               (r)  status-change log for every rider
    map                  (m)  ASCII map of riders and orders
    tick [n]             (t)  advance the simulation by n ticks
    save [path]               write the state to JSON
    history                   show command history
    help                 (h)  show the command list
    quit                 (q)  exit the program
    exit                 (x)  exit the program
"""

import logging
from typing import Callable, List, Optional, Sequence, Tuple

from path_planner import GRID_SIZE

try:  # readline enables arrow-key history where available
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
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
}

COMMANDS = {"start", "status", "orders", "riders", "map", "tick", "save",
            "history", "help", "quit", "exit"}

CANCEL_WORDS = {"cancel", "c", ""}


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        commandHistory: Chronological list of executed command strings.
    """

    def __init__(self, reader: Optional[Callable[[str], str]] = None) -> None:
        """Create the input manager.

        Args:
            reader: Function used to read a line (defaults to ``input``);
                injectable for testing.
        """
        self.commandHistory: List[str] = []
        self._reader = reader or input

    def read_line(self, prompt: str) -> str:
        """Read one raw line from the user.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped input line.
        """
        return self._reader(prompt).strip()

    def resolve_and_record(self, line: str) -> str:
        """Expand history shortcuts (``!!``, ``!n``) and record the command.

        Args:
            line: Raw input line.

        Returns:
            The command line to execute.

        Raises:
            ValueError: If a history reference cannot be resolved.
        """
        resolved = line
        if line == "!!":
            if not self.commandHistory:
                raise ValueError("No command history available.")
            resolved = self.commandHistory[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.commandHistory):
                raise ValueError(f"No history entry {index}.")
            resolved = self.commandHistory[index - 1]
        if resolved:
            self.commandHistory.append(resolved)
        return resolved

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and its arguments.

        Args:
            line: Command text.

        Returns:
            Tuple ``(command, arguments)``; command is empty for blank input.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        command = tokens[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Textual tokens ``[rx, ry, cx, cy]``.

        Returns:
            List of four integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError("Expected 4 coordinates: restaurant_x "
                             "restaurant_y customer_x customer_y.")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer.") from None
            if not 0 <= value <= GRID_SIZE:
                raise ValueError(f"{value} is outside the range "
                                 f"0-{GRID_SIZE}.")
            values.append(value)
        return values

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for order coordinates until they are valid.

        Returns:
            Four integers, or None if the user cancelled.
        """
        print("Enter: restaurant_x restaurant_y customer_x customer_y "
              "(0-800, or 'cancel')")
        while True:
            try:
                line = self.read_line("order> ")
            except EOFError:
                return None
            if line.lower() in CANCEL_WORDS:
                return None
            try:
                return self.parse_coordinates(line.split())
            except ValueError as exc:
                print(f"Invalid input: {exc} Please try again.")
