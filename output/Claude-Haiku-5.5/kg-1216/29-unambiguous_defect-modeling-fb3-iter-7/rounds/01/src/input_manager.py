"""Command parsing, shortcut handling and input validation."""

import logging
from typing import List, Optional, Sequence

from grid import MAP_SIZE

logger = logging.getLogger(__name__)

COMMANDS = {
    "start",
    "status",
    "orders",
    "riders",
    "map",
    "wait",
    "history",
    "help",
    "quit",
    "exit",
}


class InputError(ValueError):
    """Raised when user input cannot be parsed or validated."""


class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name. An empty name means a plain tick.
        arguments: Integer arguments supplied with the command.
    """

    def __init__(self, name: str, arguments: Optional[List[int]] = None) -> None:
        """Create a command with its name and integer arguments."""
        self.name = name
        self.arguments = list(arguments or [])

    def __repr__(self) -> str:
        """Return a debugging representation."""
        return f"Command({self.name!r}, {self.arguments})"


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        command_history: Raw command lines entered so far.
        shortcut_map: Mapping from shortcut keys to canonical command names.
    """

    def __init__(self) -> None:
        """Create the input manager and enable line history when available."""
        self.command_history: List[str] = []
        self.shortcut_map = {
            "s": "start",
            "st": "status",
            "o": "orders",
            "r": "riders",
            "m": "map",
            "w": "wait",
            "h": "help",
            "?": "help",
            "hist": "history",
            "q": "quit",
            "e": "exit",
        }
        try:
            import readline  # noqa: F401  (enables arrow-key history where available)
        except ImportError:
            logger.debug("readline is not available; command history limited.")

    @staticmethod
    def _to_int(token: str) -> int:
        """Convert a token to an integer or raise InputError."""
        try:
            return int(token)
        except ValueError:
            raise InputError(f"'{token}' is not an integer")

    @staticmethod
    def validate_coordinates(values: Sequence[int]) -> List[int]:
        """Validate four order coordinates.

        Args:
            values: Candidate [restaurant_x, restaurant_y, customer_x, customer_y].

        Returns:
            The validated list of integers.

        Raises:
            InputError: If the count is wrong or any value is outside 0-800.
        """
        if len(values) != 4:
            raise InputError(f"expected 4 coordinates, got {len(values)}")
        for value in values:
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
        return [int(v) for v in values]

    def parse(self, line: str) -> Command:
        """Parse a command line into a Command.

        Args:
            line: Raw text entered by the user.

        Returns:
            The parsed Command.

        Raises:
            InputError: If the command is unknown or an argument is not an integer.
        """
        tokens = line.strip().split()
        if not tokens:
            return Command("", [])
        raw_name = tokens[0].lower()
        name = self.shortcut_map.get(raw_name, raw_name)
        if name not in COMMANDS:
            raise InputError(f"unknown command '{tokens[0]}' (type 'help')")
        arguments = [self._to_int(token) for token in tokens[1:]]
        return Command(name, arguments)

    def read_command(self, prompt: str = "dispatch> ") -> Command:
        """Read one command from standard input.

        ``!!`` repeats the previous command. An empty line returns a plain
        tick command. End-of-file or Ctrl-C returns the exit command.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The parsed Command.

        Raises:
            InputError: If the line cannot be parsed.
        """
        try:
            line = input(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return Command("exit", [])
        line = line.strip()
        if line == "!!":
            if not self.command_history:
                raise InputError("no previous command to repeat")
            line = self.command_history[-1]
        command = self.parse(line)
        if line:
            self.command_history.append(line)
        return command

    def read_coordinates(
        self, prompt: str = "Enter restaurant_x restaurant_y customer_x customer_y: "
    ) -> List[int]:
        """Prompt until four valid coordinates are entered.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The four validated coordinates.

        Raises:
            InputError: If input is cancelled.
        """
        while True:
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                raise InputError("input cancelled")
            try:
                values = [self._to_int(token) for token in line.split()]
                return self.validate_coordinates(values)
            except InputError as exc:
                print(f"Invalid input: {exc}. Please try again.")
