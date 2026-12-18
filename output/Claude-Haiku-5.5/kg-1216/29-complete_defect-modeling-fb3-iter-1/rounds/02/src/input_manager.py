"""Command parsing, shortcut resolution, history and input validation."""

import logging
from typing import List, Optional, Sequence, Tuple

from path_planner import validate_coordinate

logger = logging.getLogger(__name__)

COMMANDS = {
    "start", "status", "orders", "riders", "map", "tick",
    "save", "history", "help", "quit", "exit",
}

HELP_TEXT = """Commands:
  start <rx> <ry> <cx> <cy>  Create an order (restaurant then customer, 0-800)
                             Also accepts: start rx,ry,cx,cy  or  start (prompts)
  status  (s)                Funds, riders and their orders
  orders  (o)                Details of all orders
  riders  (r)                Event log of every rider
  map     (m)                ASCII map of riders, orders and routes
  tick [n] (t)               Advance the simulation by n ticks (default 1)
  save [path] (w)            Save state to JSON (default simulation_state.json)
  history (l)                Show command history
  help    (h, ?)             Show this help
  quit / exit (q, x)         Leave the program
  !! / !n                    Repeat the last command / the n-th history entry"""


class InputManager:
    """Parses user commands and validates their arguments.

    Attributes:
        commandHistory: Every valid command line entered, in order.
        shortcutKeys: Mapping of short keys to full command names.
    """

    def __init__(self) -> None:
        self.commandHistory: List[str] = []
        self.shortcutKeys = {
            "s": "start", "st": "status", "o": "orders", "r": "riders",
            "m": "map", "t": "tick", "w": "save", "l": "history",
            "h": "help", "?": "help", "q": "quit", "x": "exit",
        }

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one raw line of user input."""
        return input(prompt)

    def resolve_command(self, raw: str) -> Tuple[Optional[str], List[str]]:
        """Turn a raw input line into a (command, arguments) pair.

        Supports shortcut keys, ``!!`` (repeat last) and ``!n`` (repeat n-th).

        Args:
            raw: The raw input line.

        Returns:
            (command, args); command is None for blank input.

        Raises:
            ValueError: For unknown commands or invalid history references.
        """
        text = raw.strip()
        if not text:
            return None, []
        if text == "!!":
            if not self.commandHistory:
                raise ValueError("No command in history to repeat")
            text = self.commandHistory[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.commandHistory):
                raise ValueError(f"History entry {index} does not exist")
            text = self.commandHistory[index - 1]

        tokens = text.replace(",", " ").split()
        name = tokens[0].lower()
        command = self.shortcutKeys.get(name, name)
        if command not in COMMANDS:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help' for the list.")
        self.commandHistory.append(text)
        return command, tokens[1:]

    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Args:
            tokens: Exactly four string tokens.

        Returns:
            [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        names = ["restaurant x", "restaurant y", "customer x", "customer y"]
        if len(tokens) != 4:
            raise ValueError("Expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
        values = []
        for token, name in zip(tokens, names):
            try:
                number = int(token)
            except ValueError:
                raise ValueError(f"{name} '{token}' is not an integer") from None
            values.append(validate_coordinate(number, name))
        return values

    def prompt_coordinates(self) -> List[str]:
        """Interactively ask for the four coordinates and return them as tokens."""
        labels = ["Restaurant x", "Restaurant y", "Customer x", "Customer y"]
        return [input(f"  {label} (0-800): ").strip() for label in labels]
