"""Command parsing, shortcut resolution and input validation."""

from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence

from path_planner import MAP_SIZE

try:  # Enables arrow-key history on supported platforms.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None


@dataclass
class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name (e.g. ``"start"``).
        arguments: Integer arguments supplied with the command.
    """

    name: str
    arguments: List[int] = field(default_factory=list)


class InputManager:
    """Parses user input and manages command history.

    Supported shortcuts: ``s`` (start), ``st`` (status), ``o`` (orders),
    ``r`` (riders), ``m`` (map), ``hi`` (history), ``h``/``?`` (help),
    ``q`` (quit). ``!!`` repeats the previous command.
    """

    COMMANDS = (
        "start",
        "status",
        "orders",
        "riders",
        "map",
        "history",
        "help",
        "quit",
        "exit",
    )
    SHORTCUTS = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "hi": "history",
        "h": "help",
        "?": "help",
        "q": "quit",
    }
    COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")

    def __init__(self, reader: Callable[[str], str] = input, max_history: int = 200) -> None:
        """Create the input manager.

        Args:
            reader: Callable used to read a line (defaults to ``input``).
            max_history: Maximum number of history entries kept.
        """
        self.command_history: List[str] = []
        self._reader = reader
        self._max_history = max_history

    def read_line(self, prompt: str) -> str:
        """Read one raw line from the user."""
        return self._reader(prompt)

    def read_command(self) -> Command:
        """Read and parse the next command, recording it in history.

        Returns:
            The parsed :class:`Command`.

        Raises:
            ValueError: If the input is empty or invalid.
            EOFError: If input is closed.
        """
        line = self.read_line("dispatch> ")
        stripped = line.strip()
        if stripped == "!!":
            if not self.command_history:
                raise ValueError("No previous command to repeat.")
            line = self.command_history[-1]
        self.record(line)
        return self.parse(line)

    def record(self, line: str) -> None:
        """Append a non-empty line to the command history."""
        if line.strip():
            self.command_history.append(line.strip())
            if len(self.command_history) > self._max_history:
                del self.command_history[0]

    def parse(self, line: str) -> Command:
        """Parse a text line into a :class:`Command`.

        Args:
            line: Raw user input.

        Returns:
            The parsed command.

        Raises:
            ValueError: If the command is unknown or arguments are not integers.
        """
        text = line.strip()
        if not text:
            raise ValueError("Empty command. Type 'help' for a list of commands.")
        tokens = text.replace(",", " ").split()
        raw_name = tokens[0].lower()
        name = self.SHORTCUTS.get(raw_name, raw_name)
        if name not in self.COMMANDS:
            raise ValueError(
                f"Unknown command '{tokens[0]}'. Type 'help' for a list of commands."
            )
        arguments: List[int] = []
        for token in tokens[1:]:
            try:
                arguments.append(int(token))
            except ValueError as exc:
                raise ValueError(f"'{token}' is not an integer.") from exc
        return Command(name, arguments)

    @staticmethod
    def validate_coordinates(values: Sequence[int]) -> List[int]:
        """Validate four coordinates (restaurant x/y, customer x/y).

        Args:
            values: Four integers.

        Returns:
            The validated list.

        Raises:
            ValueError: If the count or any value is invalid.
        """
        if len(values) != 4:
            raise ValueError(
                "start expects four integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        for value in values:
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"Coordinate {value} is out of range (0-{MAP_SIZE}).")
        return list(values)

    def read_coordinates(self) -> List[int]:
        """Interactively prompt for the four order coordinates.

        Invalid entries are reported and the prompt is repeated.

        Returns:
            Four validated integers.
        """
        values: List[int] = []
        for label in self.COORDINATE_LABELS:
            while True:
                raw = self.read_line(f"Enter {label} (0-{MAP_SIZE}): ").strip()
                try:
                    value = int(raw)
                except ValueError:
                    print(f"Error: '{raw}' is not an integer. Please try again.")
                    continue
                if not 0 <= value <= MAP_SIZE:
                    print(f"Error: {value} is out of range (0-{MAP_SIZE}). Please try again.")
                    continue
                values.append(value)
                break
        return values
