"""Command parsing, shortcut keys, history and input validation."""

import logging
from typing import Callable, List, Optional, Sequence, Tuple

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 800
HISTORY_LIMIT = 200

COMMANDS = (
    "start", "status", "orders", "riders", "map", "tick",
    "save", "history", "help", "quit", "exit",
)
ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}
POINT_LABELS = ("Restaurant X", "Restaurant Y", "Customer X", "Customer Y")


class InputError(ValueError):
    """Raised for invalid user input; the message is shown to the user."""


def parse_int(text: str, label: str) -> int:
    """Parse ``text`` as an integer.

    Raises:
        InputError: If the text is not an integer.
    """
    try:
        return int(str(text).strip())
    except ValueError:
        raise InputError(f"{label} must be an integer, got '{text}'") from None


def validate_coordinate(value: int, label: str) -> int:
    """Check that ``value`` lies in the map range 0-800.

    Raises:
        InputError: If the value is out of range.
    """
    if not COORD_MIN <= value <= COORD_MAX:
        raise InputError(
            f"{label} must be between {COORD_MIN} and {COORD_MAX}, got {value}"
        )
    return value


class InputManager:
    """Reads and interprets user commands."""

    def __init__(self, reader: Optional[Callable[[str], str]] = None) -> None:
        """Create the manager.

        Args:
            reader: Callable used to read one line (defaults to ``input``).
                Injectable for testing.
        """
        self._reader = reader or input
        self.history: List[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read one raw line from the user.

        Raises:
            EOFError: When the input stream is closed.
        """
        return self._reader(prompt)

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Parse a raw line into ``(command, arguments)``.

        Supports shortcut aliases, ``!!`` (repeat last) and ``!n`` (repeat
        the n-th history entry). Valid commands are recorded in history.

        Returns:
            ``("", [])`` for blank lines, otherwise the canonical command name
            and its arguments.

        Raises:
            InputError: For unknown commands or invalid history references.
        """
        text = line.strip()
        if not text:
            return "", []
        if text == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"no history entry {index}")
            text = self.history[index - 1]

        tokens = text.split()
        raw_cmd = tokens[0].lower()
        cmd = ALIASES.get(raw_cmd, raw_cmd)
        if cmd not in COMMANDS:
            raise InputError(
                f"unknown command '{tokens[0]}'. Type 'help' for the command list."
            )
        self._record(text)
        return cmd, tokens[1:]

    def _record(self, text: str) -> None:
        """Append a command to history, respecting the size limit."""
        self.history.append(text)
        if len(self.history) > HISTORY_LIMIT:
            del self.history[0]

    def parse_int(self, text: str, label: str) -> int:
        """Instance wrapper around :func:`parse_int`."""
        return parse_int(text, label)

    def read_order_points(
        self, args: Sequence[str]
    ) -> Tuple[Tuple[int, int], Tuple[int, int]]:
        """Obtain restaurant and customer coordinates.

        Coordinates may be given as command arguments
        (``start rx ry cx cy``); any missing values are prompted for and
        re-prompted until valid.

        Returns:
            ``((restaurant_x, restaurant_y), (customer_x, customer_y))``.

        Raises:
            InputError: If too many arguments are given or a supplied value
                is invalid.
            EOFError: If input ends while prompting.
        """
        if len(args) > 4:
            raise InputError("start expects 4 coordinates: rx ry cx cy")
        values: List[int] = []
        for index, label in enumerate(POINT_LABELS):
            if index < len(args):
                value = validate_coordinate(parse_int(args[index], label), label)
            else:
                value = self._prompt_coordinate(label)
            values.append(value)
        return (values[0], values[1]), (values[2], values[3])

    def _prompt_coordinate(self, label: str) -> int:
        """Prompt until a valid coordinate is entered."""
        while True:
            raw = self.read_line(f"{label} ({COORD_MIN}-{COORD_MAX}): ")
            try:
                return validate_coordinate(parse_int(raw, label), label)
            except InputError as exc:
                print(f"Input error: {exc}")

    @staticmethod
    def help_text() -> str:
        """Return the help message listing commands and shortcuts."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  place an order (restaurant then customer, 0-800)",
            "  status (st)          funds, riders and their current orders",
            "  orders (o)           details of all orders",
            "  riders (r)           status-change log of every rider",
            "  map (m)              ASCII map with riders and active orders",
            "  tick [n] (t)         advance the simulation by n ticks (default 1)",
            "  save [path] (sv)     save state as JSON",
            "  history              list previously entered commands",
            "  !! / !n              repeat last command / history entry n",
            "  help (h, ?)          show this help",
            "  quit (q) / exit (x)  leave the program",
        ])
