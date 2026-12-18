"""Command parsing, shortcut resolution, history and input validation."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence

from grid import MAP_SIZE

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = MAP_SIZE
MAX_TICK_STEP = 1000

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputError(ValueError):
    """Raised when user input cannot be parsed or validated."""


@dataclass
class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name (e.g. 'start').
        arguments: Integer arguments (coordinates or tick count).
        timestamp: Simulated tick when the command was entered.
        raw: The text that was entered.
    """

    name: str
    arguments: List[int] = field(default_factory=list)
    timestamp: int = 0
    raw: str = ""


class InputManager:
    """Parses lines typed by the user and keeps the command history."""

    def __init__(self, input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print) -> None:
        """Create the manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
            output_func: Function used to print prompts and messages.
        """
        self.command_history: List[str] = []
        self._input = input_func
        self._output = output_func

    def read_line(self, prompt: str) -> str:
        """Read one line of user input."""
        return self._input(prompt)

    @staticmethod
    def validate_coordinate(value: int) -> int:
        """Check that a coordinate is an integer within 0-800.

        Raises:
            InputError: If the value is out of range.
        """
        if not COORD_MIN <= value <= COORD_MAX:
            raise InputError(
                f"Coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}.")
        return value

    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Parse zero or four integer coordinates.

        Commas and brackets are accepted as separators, so the input
        ``[100,200,300,400]`` works as well as ``100 200 300 400``.

        Returns:
            An empty list if no tokens were given, otherwise four validated
            integers.

        Raises:
            InputError: If the count is wrong, a token is not an integer, or
                a value is out of range.
        """
        cleaned = " ".join(tokens)
        for ch in ",[]":
            cleaned = cleaned.replace(ch, " ")
        parts = cleaned.split()
        if not parts:
            return []
        values: List[int] = []
        for part in parts:
            try:
                values.append(int(part))
            except ValueError:
                raise InputError(
                    f"'{part}' is not an integer. Coordinates must be whole numbers.")
        if len(values) != 4:
            raise InputError(
                f"Expected 4 coordinates but got {len(values)}: "
                "restaurant_x restaurant_y customer_x customer_y")
        return [self.validate_coordinate(v) for v in values]

    def prompt_coordinates(self) -> List[int]:
        """Ask the user for four coordinates until they are valid.

        Returns:
            Four validated integers, or an empty list if the user cancels by
            entering a blank line.
        """
        prompt = ("Enter restaurant_x restaurant_y customer_x customer_y "
                  f"({COORD_MIN}-{COORD_MAX}), or blank to cancel: ")
        while True:
            line = self.read_line(prompt)
            if not line.strip():
                return []
            try:
                return self.parse_coordinates(line.split())
            except InputError as exc:
                self._output(f"Input error: {exc}")

    def _expand_history(self, text: str) -> str:
        """Expand '!!' (last command) and '!n' (n-th command) references."""
        if text == "!!":
            if not self.command_history:
                raise InputError("No previous command in history.")
            return self.command_history[-1]
        index_text = text[1:]
        if index_text.isdigit():
            index = int(index_text)
            if 1 <= index <= len(self.command_history):
                return self.command_history[index - 1]
            raise InputError(f"History entry {index} does not exist.")
        raise InputError(f"Unknown history reference '{text}'.")

    def parse(self, line: str, tick: int = 0) -> Optional[Command]:
        """Parse one line of user input.

        Args:
            line: Raw text typed by the user.
            tick: Current simulated tick, stored in the command.

        Returns:
            A Command, or None if the line is blank.

        Raises:
            InputError: If the command is unknown or its arguments are invalid.
        """
        text = line.strip()
        if not text:
            return None
        if text.startswith("!"):
            text = self._expand_history(text)
        tokens = text.split()
        key = tokens[0].lower()
        name = COMMAND_ALIASES.get(key)
        if name is None:
            raise InputError(
                f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
        args = tokens[1:]
        arguments: List[int] = []
        if name == "start":
            arguments = self.parse_coordinates(args)
        elif name == "tick":
            if len(args) > 1:
                raise InputError("'tick' takes at most one argument: the tick count.")
            if args:
                try:
                    steps = int(args[0])
                except ValueError:
                    raise InputError(f"'{args[0]}' is not a whole number.")
                if not 1 <= steps <= MAX_TICK_STEP:
                    raise InputError(f"Tick count must be between 1 and {MAX_TICK_STEP}.")
                arguments = [steps]
        elif args:
            raise InputError(f"'{name}' does not take arguments.")
        self.command_history.append(text)
        return Command(name=name, arguments=arguments, timestamp=tick, raw=text)
