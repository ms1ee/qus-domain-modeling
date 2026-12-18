"""Command parsing, shortcut keys, command history and input validation."""

from typing import List, Tuple

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

COMMAND_ALIASES = {
    "s": "start",
    "start": "start",
    "st": "status",
    "status": "status",
    "o": "orders",
    "orders": "orders",
    "r": "riders",
    "riders": "riders",
    "m": "map",
    "map": "map",
    "t": "tick",
    "tick": "tick",
    "w": "save",
    "save": "save",
    "hist": "history",
    "history": "history",
    "h": "help",
    "?": "help",
    "help": "help",
    "q": "quit",
    "quit": "quit",
    "exit": "quit",
}

COORD_MIN = 0
COORD_MAX = 1000
COORD_NAMES = ("restaurant x", "restaurant y", "customer x", "customer y")


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        prompt: Prompt string shown before each command.
        history: Every non-empty command entered so far.
    """

    def __init__(self, prompt: str = "dispatch> ") -> None:
        """Create the input manager.

        Args:
            prompt: Text displayed before reading a command.
        """
        self.prompt = prompt
        self.history: List[str] = []
        self._last: str = ""

    def read_command(self) -> str:
        """Read one line from the user, expanding '!!' to the previous command.

        Returns:
            The stripped command line (may be empty).

        Raises:
            EOFError: If the input stream is closed.
        """
        line = input(self.prompt).strip()
        if line == "!!":
            if not self._last:
                print("No previous command to repeat.")
                return ""
            line = self._last
            print(f"Repeating: {line}")
        if line:
            self.history.append(line)
            self._last = line
        return line

    @staticmethod
    def parse(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple of (command name or "" if empty, argument tokens).
        """
        tokens = line.split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        return COMMAND_ALIASES.get(word, word), tokens[1:]

    @staticmethod
    def parse_coordinate(token: str, name: str) -> int:
        """Validate a single coordinate token.

        Args:
            token: Text entered by the user.
            name: Human-readable name used in error messages.

        Returns:
            The integer value.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"{name} '{token}' is not an integer") from None
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(f"{name} {value} is out of range {COORD_MIN}-{COORD_MAX}")
        return value

    @classmethod
    def parse_coordinates(cls, tokens: List[str]) -> List[int]:
        """Validate four coordinate tokens (restaurant x/y, customer x/y).

        Args:
            tokens: Exactly four tokens.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count or any value is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"start needs 4 integers (restaurant x y, customer x y), got {len(tokens)}"
            )
        return [cls.parse_coordinate(t, n) for t, n in zip(tokens, COORD_NAMES)]

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask for the four coordinates, re-asking on invalid input.

        Returns:
            List of four validated integers.
        """
        print(f"Enter coordinates in the range {COORD_MIN}-{COORD_MAX}.")
        values: List[int] = []
        for name in COORD_NAMES:
            while True:
                token = input(f"  {name}: ").strip()
                try:
                    values.append(self.parse_coordinate(token, name))
                    break
                except ValueError as exc:
                    print(f"  Invalid input: {exc}. Please try again.")
        return values
