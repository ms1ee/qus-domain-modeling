"""Command parsing, shortcut resolution, history and input validation."""

import logging

try:  # Enables line editing and up/down history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - e.g. Windows
    readline = None

logger = logging.getLogger("dispatch.input")

COORD_MIN = 0
COORD_MAX = 800
TICK_MIN = 1
TICK_MAX = 10000

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "d": "drain",
    "sv": "save",
    "ld": "load",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputManager:
    """Reads, validates and parses user commands."""

    def __init__(self, input_func=None):
        """Create an input manager.

        Args:
            input_func: Optional replacement for the built-in ``input``.
        """
        self._input = input_func or input
        self.history = []

    def read_line(self, prompt=""):
        """Read one command line, stripping whitespace and expanding ``!!``.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            The command text (possibly empty).

        Raises:
            EOFError: When input is closed.
        """
        raw = self._input(prompt)
        text = (raw or "").strip()
        if text == "!!":
            if not self.history:
                print("No previous command to repeat.")
                return ""
            text = self.history[-1]
        if text:
            self.history.append(text)
        return text

    @staticmethod
    def parse(text):
        """Split a command line into a canonical command name and arguments.

        Args:
            text: Raw command text.

        Returns:
            Tuple (command, args). command is None for blank input.
        """
        parts = text.split()
        if not parts:
            return None, []
        word = parts[0].lower()
        return SHORTCUTS.get(word, word), parts[1:]

    @staticmethod
    def validate_coordinate(value):
        """Validate that ``value`` is an integer within 0-800.

        Args:
            value: Integer candidate.

        Returns:
            The validated integer.

        Raises:
            ValueError: If out of range.
        """
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"coordinate {value} is outside the allowed range "
                f"{COORD_MIN}-{COORD_MAX}"
            )
        return value

    @classmethod
    def parse_coordinates(cls, text):
        """Parse four integer coordinates separated by spaces or commas.

        Args:
            text: Text such as ``"100 200 300 400"``.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: On wrong count, non-integer tokens or out-of-range values.
        """
        tokens = text.replace(",", " ").split()
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant x y, customer x y), got {len(tokens)}"
            )
        values = []
        for token in tokens:
            try:
                number = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            values.append(cls.validate_coordinate(number))
        return values

    @staticmethod
    def parse_int(token, minimum, maximum, name="value"):
        """Parse a bounded integer argument.

        Args:
            token: String to parse.
            minimum: Lowest accepted value.
            maximum: Highest accepted value.
            name: Name used in error messages.

        Returns:
            The parsed integer.

        Raises:
            ValueError: If not an integer or out of bounds.
        """
        try:
            number = int(token)
        except (TypeError, ValueError):
            raise ValueError(f"{name} '{token}' is not an integer") from None
        if not minimum <= number <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        return number

    @staticmethod
    def tick_count_from_args(args):
        """Return the tick count argument (default 1) validated for ``tick``."""
        if not args:
            return 1
        return InputManager.parse_int(args[0], TICK_MIN, TICK_MAX, "tick count")

    def read_coordinates(self):
        """Interactively read order coordinates until valid input is given.

        Returns:
            List of four validated integers, or None if the user cancels with
            a blank line.
        """
        prompt = ("Enter restaurant x y and customer x y (0-800), "
                  "blank to cancel: ")
        while True:
            raw = self._input(prompt)
            text = (raw or "").strip()
            if not text:
                return None
            try:
                return self.parse_coordinates(text)
            except ValueError as exc:
                print(f"Invalid input: {exc}. Please try again.")
