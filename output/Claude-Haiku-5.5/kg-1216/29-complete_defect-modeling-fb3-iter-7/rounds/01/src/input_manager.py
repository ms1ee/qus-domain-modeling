"""Command parsing, input validation, shortcuts and command history."""

from typing import Callable, List, Sequence, Tuple

from path_planner import MAP_SIZE

COMMAND_ALIASES = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "n": "start",
    "q": "quit",
    "x": "quit",
    "exit": "quit",
}


class CommandError(ValueError):
    """Raised for invalid command input (for example, an unknown history index)."""


class InputManager:
    """Reads, resolves and parses user commands.

    Attributes:
        command_history: Commands entered so far, in order.
    """

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create an input manager.

        Args:
            reader: Function used to read a line (``input`` by default).
        """
        self.command_history: List[str] = []
        self._reader = reader

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line, resolve shortcuts and record it in the history.

        Returns:
            The resolved command line. Returns ``"quit"`` on end of input.

        Raises:
            CommandError: If a history shortcut cannot be resolved.
        """
        try:
            raw = self._reader(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return "quit"
        return self.resolve(raw.strip())

    def resolve(self, line: str) -> str:
        """Expand history shortcuts (``!!``, ``!n``) and record the command.

        Args:
            line: Raw input line.

        Returns:
            The command line to execute.

        Raises:
            CommandError: If the shortcut refers to a missing history entry.
        """
        if line == "!!":
            if not self.command_history:
                raise CommandError("No previous command to repeat.")
            line = self.command_history[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                raise CommandError(f"No history entry #{index}.")
            line = self.command_history[index - 1]
        if line:
            self.command_history.append(line)
        return line

    @staticmethod
    def parse(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Commas are treated as separators, so ``start 1,2,3,4`` works.

        Args:
            line: Command line.

        Returns:
            Tuple of (command name in lower case, argument tokens).
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        command = tokens[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, tokens[1:]

    @staticmethod
    def parse_int(token: str, label: str) -> int:
        """Parse an integer token with a descriptive error message.

        Raises:
            ValueError: If the token is not an integer.
        """
        try:
            return int(token)
        except ValueError:
            raise ValueError(f"{label} must be an integer, got '{token}'") from None

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate the four order coordinates.

        Args:
            tokens: Four tokens: restaurant_x, restaurant_y, customer_x, customer_y.

        Returns:
            The four validated integers.

        Raises:
            ValueError: On wrong count, non-integer values or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integers (restaurant_x restaurant_y customer_x customer_y), "
                f"got {len(tokens)}"
            )
        names = ("restaurant x", "restaurant y", "customer x", "customer y")
        values = []
        for token, name in zip(tokens, names):
            value = InputManager.parse_int(token, name)
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"{name} {value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def history_lines(self) -> List[str]:
        """Return the command history as numbered lines."""
        return [f"{index:>4}  {line}" for index, line in enumerate(self.command_history, 1)]
