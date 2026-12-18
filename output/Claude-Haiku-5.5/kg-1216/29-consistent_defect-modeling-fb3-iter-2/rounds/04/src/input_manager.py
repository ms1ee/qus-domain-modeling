"""Command parsing, shortcut handling, history and input validation."""

from typing import Callable, List, Optional, Tuple

from order_model import MAP_SIZE

COMMANDS = (
    "start", "status", "orders", "riders", "map", "tick", "save",
    "history", "help", "quit", "exit",
)

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
    "hist": "history",
}

COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")
MAX_HISTORY = 100
MAX_TICKS_AT_ONCE = 10000


def parse_coordinate(text: str, label: str) -> int:
    """Convert one user-entered coordinate to an integer in range.

    Args:
        text: Raw text typed by the user.
        label: Human-readable name used in error messages.

    Returns:
        The integer value.

    Raises:
        ValueError: If the text is not an integer or is outside 0-800.
    """
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be an integer, got '{text}'")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{label} must be between 0 and {MAP_SIZE}, got {value}")
    return value


class InputManager:
    """Parses command lines and manages the command history.

    Attributes:
        command_history: Previously executed command lines, oldest first.
    """

    def __init__(self, max_history: int = MAX_HISTORY) -> None:
        """Create an input manager with an empty history.

        Args:
            max_history: Maximum number of remembered command lines.
        """
        self.command_history: List[str] = []
        self.max_history = max_history

    def resolve(self, raw: Optional[str]) -> Optional[str]:
        """Expand history shortcuts and record the command.

        Supports ``!!`` (repeat last command) and ``!n`` (repeat command n
        from ``history``).

        Args:
            raw: Raw line read from the user.

        Returns:
            The command line to execute, or None for a blank line.

        Raises:
            ValueError: If a history shortcut refers to a missing entry.
        """
        if raw is None:
            return None
        line = raw.strip()
        if not line:
            return None
        if line == "!!":
            if not self.command_history:
                raise ValueError("no previous command in history")
            line = self.command_history[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                raise ValueError(f"no history entry {index}")
            line = self.command_history[index - 1]
        self.command_history.append(line)
        if len(self.command_history) > self.max_history:
            del self.command_history[0]
        return line

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Non-empty command line.

        Returns:
            ``(command_name, arguments)``.

        Raises:
            ValueError: If the line is empty or the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise ValueError("empty command")
        word = tokens[0].lower()
        name = ALIASES.get(word, word)
        if name not in COMMANDS:
            raise ValueError(f"unknown command '{tokens[0]}'. Type 'help' for a list.")
        return name, tokens[1:]

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Four strings ``restaurant_x restaurant_y customer_x customer_y``.

        Returns:
            List of four integers.

        Raises:
            ValueError: If the count is wrong or a value is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "start needs 4 integers: restaurant_x restaurant_y "
                f"customer_x customer_y (got {len(tokens)})")
        return [parse_coordinate(t, label)
                for t, label in zip(tokens, COORDINATE_LABELS)]

    def prompt_coordinates(self, input_func: Callable[[str], str],
                           output: Callable[[str], None]) -> Optional[List[int]]:
        """Interactively ask for the four coordinates.

        Invalid entries are reported and re-asked. A blank entry cancels.

        Args:
            input_func: Function used to read a line (e.g. ``input``).
            output: Function used to print messages.

        Returns:
            List of four integers, or None if the user cancelled.
        """
        values: List[int] = []
        for label in COORDINATE_LABELS:
            while True:
                raw = input_func(f"  {label} (0-{MAP_SIZE}, blank to cancel): ")
                if raw is None or not raw.strip():
                    return None
                try:
                    values.append(parse_coordinate(raw.strip(), label))
                    break
                except ValueError as exc:
                    output(f"  Invalid input: {exc}")
        return values

    def parse_tick_count(self, tokens: List[str]) -> int:
        """Return the number of extra ticks requested by ``tick [n]``.

        Args:
            tokens: Arguments following the ``tick`` command.

        Returns:
            Positive integer count (default 1).

        Raises:
            ValueError: If the count is not a positive integer within limits.
        """
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise ValueError(f"tick count must be an integer, got '{tokens[0]}'")
        if not 1 <= count <= MAX_TICKS_AT_ONCE:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_AT_ONCE}")
        return count
