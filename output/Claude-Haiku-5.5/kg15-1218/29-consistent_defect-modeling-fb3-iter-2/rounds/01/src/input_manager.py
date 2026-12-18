"""Command parsing, shortcut resolution, history and input validation."""

from typing import Callable, List, Optional, Sequence, Tuple

try:  # enables line editing and arrow-key history on supported platforms
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORD_MIN = 0
COORD_MAX = 800
COORD_LABELS = (
    "Restaurant x",
    "Restaurant y",
    "Customer x",
    "Customer y",
)


class InputManager:
    """Reads user input, parses commands and validates coordinates."""

    def __init__(self, input_func: Optional[Callable[[str], str]] = None,
                 output_func: Optional[Callable[[str], None]] = None) -> None:
        """Create an input manager.

        Args:
            input_func: Function used to read a line (defaults to ``input``).
            output_func: Function used to print messages (defaults to ``print``).
        """
        self.command_history: List[str] = []
        self._input = input_func or input
        self._output = output_func or print

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line, strip it and record it in the history.

        Raises:
            EOFError: If the input stream is closed.
        """
        line = self._input(prompt).strip()
        if line:
            self.command_history.append(line)
        return line

    @staticmethod
    def parse_command(line: str) -> Tuple[Optional[str], List[str]]:
        """Split a command line into a canonical command and its arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command_or_None, argument_list)``.
        """
        tokens = line.strip().split()
        if not tokens:
            return None, []
        return COMMAND_ALIASES.get(tokens[0].lower()), tokens[1:]

    @staticmethod
    def parse_int(token: str, label: str = "value") -> int:
        """Convert a token to an integer with a clear error message.

        Raises:
            ValueError: If the token is not an integer.
        """
        try:
            return int(token)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} '{token}' is not an integer") from exc

    @staticmethod
    def validate_coordinate(value: int, label: str = "Coordinate") -> int:
        """Ensure a coordinate lies within the allowed map range.

        Raises:
            ValueError: If the value is outside 0-800.
        """
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"{label} {value} is out of range ({COORD_MIN}-{COORD_MAX})"
            )
        return value

    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Parse and validate exactly four order coordinates.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for token, label in zip(tokens, COORD_LABELS):
            number = self.parse_int(token, label)
            values.append(self.validate_coordinate(number, label))
        return values

    def request_order_coordinates(self, args: Sequence[str]) -> List[int]:
        """Return order coordinates from arguments or interactive prompts.

        Args:
            args: Arguments given after the ``start`` command.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.
        """
        if args:
            return self.parse_coordinates(args)
        values: List[int] = []
        for label in COORD_LABELS:
            while True:
                raw = self.read_line(f"{label} ({COORD_MIN}-{COORD_MAX}): ")
                try:
                    number = self.parse_int(raw, label)
                    values.append(self.validate_coordinate(number, label))
                    break
                except ValueError as exc:
                    self._output(f"Invalid input: {exc}. Please try again.")
        return values

    def parse_tick_count(self, args: Sequence[str]) -> int:
        """Return the number of ticks requested by the ``tick`` command.

        Raises:
            ValueError: If the count is not a positive integer up to 1000.
        """
        if not args:
            return 1
        count = self.parse_int(args[0], "Tick count")
        if not 1 <= count <= 1000:
            raise ValueError("Tick count must be between 1 and 1000")
        return count
