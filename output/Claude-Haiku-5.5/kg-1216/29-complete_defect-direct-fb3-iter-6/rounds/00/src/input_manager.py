"""Command parsing, shortcut resolution, history and input validation."""

from __future__ import annotations

import logging
from typing import Sequence

from order_model import validate_coordinate

logger = logging.getLogger(__name__)

COMMAND_SHORTCUTS: dict[str, tuple[str, ...]] = {
    "start": ("s", "new"),
    "status": ("st", "stat"),
    "orders": ("o", "ord"),
    "riders": ("r", "rider"),
    "map": ("m",),
    "tick": ("t", "wait"),
    "save": (),
    "load": (),
    "history": ("hist",),
    "help": ("h", "?"),
    "quit": ("q", "exit"),
}

COMMAND_ALIASES: dict[str, str] = {}
for _canonical, _shortcuts in COMMAND_SHORTCUTS.items():
    COMMAND_ALIASES[_canonical] = _canonical
    for _shortcut in _shortcuts:
        COMMAND_ALIASES[_shortcut] = _canonical


class InputManager:
    """Reads, parses and validates user commands.

    Supports shortcut keys (see ``COMMAND_SHORTCUTS``), command history with
    ``!!`` (repeat last) and ``!n`` (repeat the n-th command), and uses the
    ``readline`` module when it is available on the platform.
    """

    def __init__(self, max_history: int = 200) -> None:
        """Create the input manager.

        Args:
            max_history: Maximum number of commands kept in history.
        """
        self._history: list[str] = []
        self._max_history = max_history
        self._readline = None
        try:
            import readline  # noqa: F401  (enables line editing and history)

            self._readline = readline
        except ImportError:
            logger.debug("readline is not available on this platform")

    @property
    def history(self) -> list[str]:
        """Copy of the recorded command history."""
        return list(self._history)

    def read_line(self, prompt: str) -> str:
        """Read one line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped line.

        Raises:
            EOFError: If input is closed.
        """
        return input(prompt).strip()

    def expand(self, line: str) -> str:
        """Expand history references ``!!`` and ``!n``.

        Args:
            line: Raw user input.

        Returns:
            The command to execute.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        text = line.strip()
        if text == "!!":
            if not self._history:
                raise ValueError("no previous command in history")
            return self._history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self._history):
                raise ValueError(f"history entry {index} does not exist")
            return self._history[index - 1]
        return text

    def record(self, line: str) -> None:
        """Store a command in history (and readline history if available)."""
        if not line:
            return
        self._history.append(line)
        if len(self._history) > self._max_history:
            del self._history[: len(self._history) - self._max_history]
        if self._readline is not None:
            try:
                self._readline.add_history(line)
            except Exception:  # pragma: no cover - platform specific
                logger.debug("readline history update failed")

    @staticmethod
    def parse(line: str) -> tuple[str, list[str]]:
        """Split a command line into the command word and its arguments.

        Commas are treated as separators, so ``10,20,30,40`` works.

        Returns:
            Tuple ``(word, args)``; ``word`` is lower-case and empty when the
            line is blank.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        return tokens[0].lower(), tokens[1:]

    @staticmethod
    def resolve(word: str) -> str | None:
        """Map a command word or shortcut to its canonical command name.

        Returns:
            Canonical command name, or ``None`` if unknown.
        """
        return COMMAND_ALIASES.get(word.lower())

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> list[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``
                as strings.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: On wrong count, non-integer text or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y "
                f"(got {len(tokens)})"
            )
        names = ("restaurant x", "restaurant y", "customer x", "customer y")
        values: list[int] = []
        for token, name in zip(tokens, names):
            try:
                number = int(token)
            except ValueError as exc:
                raise ValueError(f"{name} '{token}' is not an integer") from exc
            values.append(validate_coordinate(number, name))
        return values
