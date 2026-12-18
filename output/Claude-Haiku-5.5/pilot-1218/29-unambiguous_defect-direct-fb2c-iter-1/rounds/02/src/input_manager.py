"""Command parsing and input validation for the command-line interface."""

from typing import Dict, List, Sequence, Tuple

from config import MAP_SIZE, SIMULATION_STEP_LIMIT


class InputError(Exception):
    """Raised for invalid user input or commands."""


COMMAND_ALIASES: Dict[str, str] = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "step": "step", "t": "step",
    "save": "save",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputManager:
    """Parses command lines and validates their arguments."""

    @staticmethod
    def parse_line(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw user input.

        Returns:
            Tuple (canonical command, argument tokens).

        Raises:
            InputError: If the line is empty or the command is unknown.
        """
        parts = line.strip().split()
        if not parts:
            raise InputError("empty command")
        key = parts[0].lower()
        if key not in COMMAND_ALIASES:
            raise InputError(f"unknown command '{parts[0]}'. Type 'help' for the list.")
        return COMMAND_ALIASES[key], parts[1:]

    @staticmethod
    def parse_int(token: str, name: str) -> int:
        """Parse a strictly integer token.

        Args:
            token: Text to parse.
            name: Field name used in error messages.

        Returns:
            The integer value.

        Raises:
            InputError: If the token is not an integer.
        """
        try:
            return int(token)
        except (TypeError, ValueError):
            raise InputError(f"{name} must be an integer, got '{token}'") from None

    @classmethod
    def validate_coordinate(cls, value: int, name: str) -> int:
        """Check that a coordinate lies within the map bounds.

        Args:
            value: Coordinate value.
            name: Field name used in error messages.

        Returns:
            The validated value.

        Raises:
            InputError: If the value is outside [0, MAP_SIZE].
        """
        if not 0 <= value <= MAP_SIZE:
            raise InputError(f"{name}={value} is out of range 0-{MAP_SIZE}")
        return value

    @classmethod
    def parse_coordinates(cls, tokens: Sequence[str]) -> Tuple[int, int, int, int]:
        """Parse and validate the four order coordinates.

        Args:
            tokens: Exactly four tokens: restaurant_x, restaurant_y,
                customer_x, customer_y.

        Returns:
            Tuple of four validated integers.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError("expected 4 coordinates: restaurant_x restaurant_y "
                             "customer_x customer_y")
        names = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
        values = []
        for token, name in zip(tokens, names):
            value = cls.parse_int(token, name)
            values.append(cls.validate_coordinate(value, name))
        return values[0], values[1], values[2], values[3]

    @classmethod
    def parse_steps(cls, tokens: Sequence[str]) -> int:
        """Parse the optional tick count for the ``step`` command.

        Args:
            tokens: Zero or one token.

        Returns:
            Number of ticks to advance (default 1).

        Raises:
            InputError: If the argument is invalid or out of range.
        """
        if not tokens:
            return 1
        if len(tokens) > 1:
            raise InputError("usage: step [n]")
        steps = cls.parse_int(tokens[0], "step count")
        if not 1 <= steps <= SIMULATION_STEP_LIMIT:
            raise InputError(f"step count must be between 1 and {SIMULATION_STEP_LIMIT}")
        return steps
