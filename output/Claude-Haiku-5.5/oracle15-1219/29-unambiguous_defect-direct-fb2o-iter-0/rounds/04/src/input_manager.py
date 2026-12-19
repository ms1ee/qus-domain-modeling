"""Command parsing, input validation and command history."""

from typing import Callable, List, Optional, Sequence, Tuple

from path_planner import MAP_SIZE

COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
            "save", "history", "help", "quit", "exit")
ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "history",
    "?": "help",
    "q": "quit",
    "x": "exit",
}
MAX_TICKS_PER_COMMAND = 1000


class InputError(ValueError):
    """Raised when user input cannot be parsed or validated."""


class InputManager:
    """Read, parse and validate user commands.

    Supports single-letter shortcuts, ``!!`` to repeat the previous command,
    and a session command history. Arrow-key history is enabled when the
    platform provides the ``readline`` module.
    """

    def __init__(self, input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print,
                 prompt: str = "dispatch> "):
        """Create the input manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
            output_func: Function used to print messages.
            prompt: Prompt shown before each command.
        """
        self._input = input_func
        self._output = output_func
        self._prompt = prompt
        self.history: List[str] = []
        self._setup_readline()

    @staticmethod
    def _setup_readline() -> None:
        """Enable line editing and arrow-key history when available."""
        try:
            import readline  # noqa: F401  pylint: disable=unused-import
        except ImportError:
            pass

    def read_command(self) -> str:
        """Read one raw command line.

        Returns:
            The stripped command text (possibly empty).

        Raises:
            InputError: If ``!!`` is used with an empty history.
        """
        raw = self._input(self._prompt).strip()
        if raw == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            raw = self.history[-1]
        if raw:
            self.history.append(raw)
        return raw

    @staticmethod
    def parse_command(raw: str) -> Tuple[str, List[str]]:
        """Split a raw line into a canonical command name and arguments.

        Args:
            raw: The raw input line.

        Returns:
            ``(command, args)``; command is an empty string for blank input.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = raw.replace(",", " ").split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        command = ALIASES.get(word, word)
        if command not in COMMANDS:
            raise InputError(f"unknown command '{tokens[0]}' (type 'help')")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            A list of four integers in the range 0-800.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(
                f"expected 4 integers (restaurant x y, customer x y), got {len(tokens)}")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise InputError(f"'{token}' is not an integer")
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"{value} is outside the 0-{MAP_SIZE} range")
            values.append(value)
        return values

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for order coordinates until valid or cancelled.

        Returns:
            The validated coordinates, or None if the user cancelled.
        """
        while True:
            raw = self._input("coords> ").strip()
            if raw.lower() in ("", "cancel", "c"):
                return None
            try:
                return self.parse_coordinates(raw.replace(",", " ").split())
            except InputError as exc:
                self._output(f"Invalid input: {exc}. Try again or type 'cancel'.")

    @staticmethod
    def parse_count(tokens: Sequence[str], default: int = 1) -> int:
        """Parse an optional positive tick count argument.

        Raises:
            InputError: If the value is not a positive integer within range.
        """
        if not tokens:
            return default
        try:
            value = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer")
        if not 1 <= value <= MAX_TICKS_PER_COMMAND:
            raise InputError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        return value
