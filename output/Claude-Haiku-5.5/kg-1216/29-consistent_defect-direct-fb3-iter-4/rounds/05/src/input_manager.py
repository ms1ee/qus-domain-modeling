"""Command parsing, input validation, shortcuts and command history."""

from typing import Callable, Dict, List, Tuple

COORD_MIN = 0
COORD_MAX = 1000

COMMAND_ALIASES: Dict[str, str] = {
    "start": "start",
    "s": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "save": "save",
    "history": "history",
    "hist": "history",
    "help": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}


class InputManager:
    """Reads, resolves and validates user commands.

    Shortcut support:
        * ``!!`` repeats the previous command.
        * ``!n`` repeats the n-th command in the history (1-based).
        * Single-letter aliases such as ``s``, ``o``, ``r``, ``m``, ``q``.
    """

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Create an input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
        """
        self._reader = reader
        self.history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one raw line from the user.

        Args:
            prompt: Prompt text shown to the user.
        """
        return self._reader(prompt)

    def record(self, line: str) -> None:
        """Append a command to the history.

        Args:
            line: Command text that was executed.
        """
        stripped = line.strip()
        if stripped:
            self.history.append(stripped)

    def resolve_shortcut(self, line: str) -> str:
        """Expand history shortcuts ``!!`` and ``!n``.

        Args:
            line: Raw user input.

        Returns:
            The command text to execute.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.history:
                raise ValueError("No previous command in history.")
            return self.history[-1]
        if stripped.startswith("!") and stripped[1:].isdigit():
            index = int(stripped[1:])
            if index < 1 or index > len(self.history):
                raise ValueError(f"History entry {index} does not exist.")
            return self.history[index - 1]
        return stripped

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Command text.

        Returns:
            Tuple ``(command_name, arguments)``.

        Raises:
            ValueError: If the line is empty or the command is unknown.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            raise ValueError("Empty command.")
        name = tokens[0].lower()
        if name not in COMMAND_ALIASES:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
        return COMMAND_ALIASES[name], tokens[1:]

    @staticmethod
    def validate_coordinates(values: List[int]) -> None:
        """Check that every coordinate lies in the accepted range.

        Args:
            values: Integer coordinates.

        Raises:
            ValueError: If a value is outside COORD_MIN..COORD_MAX.
        """
        for value in values:
            if value < COORD_MIN or value > COORD_MAX:
                raise ValueError(
                    f"Coordinate {value} is out of range ({COORD_MIN}-{COORD_MAX})."
                )

    @classmethod
    def parse_coordinates(cls, tokens: List[str]) -> List[int]:
        """Parse exactly four integer coordinates.

        Args:
            tokens: Textual tokens: restaurant x, restaurant y, customer x,
                customer y.

        Returns:
            List of four integers.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y."
            )
        values: List[int] = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError as exc:
                raise ValueError(f"'{token}' is not an integer.") from exc
        cls.validate_coordinates(values)
        return values
