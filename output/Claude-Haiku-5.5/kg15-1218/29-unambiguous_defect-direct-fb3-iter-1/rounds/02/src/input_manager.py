"""Command parsing, shortcut handling, history, and input validation."""

from typing import Callable, List, Optional, Tuple

from path_planner import MAP_SIZE

try:  # Enables arrow-key history on platforms that support readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None


class InputManager:
    """Reads and validates user commands."""

    ALIASES = {
        "a": "start",
        "n": "start",
        "s": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "w": "save",
        "y": "history",
        "h": "help",
        "?": "help",
        "q": "quit",
        "x": "exit",
    }

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        """Create the input manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
        """
        self._input = input_func
        self.history: List[str] = []

    def read_command(self, prompt: str = "dispatch> ") -> Tuple[str, List[str]]:
        """Read one command line and resolve shortcuts.

        ``!!`` repeats the previous command.

        Args:
            prompt: Prompt shown to the user.

        Returns:
            Tuple ``(command_name, arguments)``. The name is empty for a blank line.
        """
        raw = self._input(prompt).strip()
        if raw == "!!":
            if not self.history:
                return "", []
            raw = self.history[-1]
        if raw:
            self.history.append(raw)
        tokens = raw.split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        return self.ALIASES.get(name, name), tokens[1:]

    @staticmethod
    def parse_int(token: str, name: str, low: int, high: int) -> int:
        """Parse and range-check one integer token.

        Args:
            token: Text to parse.
            name: Human-readable name used in error messages.
            low: Minimum allowed value.
            high: Maximum allowed value.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"{name} '{token}' is not an integer") from None
        if not low <= value <= high:
            raise ValueError(f"{name} {value} is out of range {low}-{high}")
        return value

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four coordinates: restaurant x/y then customer x/y.

        Commas are accepted as separators.

        Args:
            tokens: Raw tokens from the command line.

        Returns:
            List of four integers ``[rx, ry, cx, cy]``.

        Raises:
            ValueError: If the count, type, or range is wrong.
        """
        joined = " ".join(tokens).replace(",", " ")
        parts = joined.split()
        if len(parts) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x customer_y), got {len(parts)}"
            )
        names = ("restaurant x", "restaurant y", "customer x", "customer y")
        return [self.parse_int(p, n, 0, MAP_SIZE) for p, n in zip(parts, names)]

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for order coordinates until valid or cancelled.

        Returns:
            List of four integers, or None if the user cancelled.
        """
        print("Enter: restaurant_x restaurant_y customer_x customer_y (0-800), or 'cancel'.")
        while True:
            line = self._input("order> ").strip()
            if line.lower() == "cancel":
                return None
            try:
                return self.parse_coordinates(line.split())
            except ValueError as exc:
                print(f"Invalid input: {exc}. Please try again.")
