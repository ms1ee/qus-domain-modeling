"""Command parsing, coordinate validation and command history."""

from typing import Callable, List, Optional, Tuple

from order_model import COORD_MAX, COORD_MIN

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
    "v": "save",
}


class InputManager:
    """Reads commands from the user and validates their arguments."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        prompt: str = "dispatch> ",
    ) -> None:
        """Create an input manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
            prompt: Prompt shown before each command.
        """
        self._input = input_func
        self._prompt = prompt
        self.history: List[str] = []
        self._enable_readline()

    @staticmethod
    def _enable_readline() -> None:
        """Enable line editing and up/down history when readline is available."""
        try:
            import readline  # noqa: F401
        except ImportError:
            pass

    def read_line(self) -> Optional[str]:
        """Read one raw command line.

        ``!!`` repeats the previous command. Returns None on end of input.
        """
        try:
            raw = self._input(self._prompt)
        except (EOFError, KeyboardInterrupt):
            return None
        line = raw.strip()
        if line == "!!":
            line = self.history[-1] if self.history else ""
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def parse(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and its arguments."""
        parts = line.split()
        if not parts:
            return "", []
        command = parts[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        return command, parts[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four coordinates: restaurant x/y then customer x/y.

        Raises:
            ValueError: With a clear message if the count, type or range is
                wrong.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values: List[int] = []
        for token in tokens:
            try:
                number = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer")
            if not COORD_MIN <= number <= COORD_MAX:
                raise ValueError(
                    f"coordinate {number} is outside the range "
                    f"{COORD_MIN}-{COORD_MAX}"
                )
            values.append(number)
        return values

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for four valid coordinates.

        Returns:
            The four integers, or None if the user cancels with a blank line
            or the input ends.
        """
        print("Enter: restaurant_x restaurant_y customer_x customer_y "
              "(0-800, blank to cancel)")
        while True:
            try:
                raw = self._input("  coords> ")
            except (EOFError, KeyboardInterrupt):
                return None
            text = raw.strip()
            if not text:
                return None
            try:
                return self.parse_coordinates(text.split())
            except ValueError as exc:
                print(f"Invalid input: {exc}. Try again.")
