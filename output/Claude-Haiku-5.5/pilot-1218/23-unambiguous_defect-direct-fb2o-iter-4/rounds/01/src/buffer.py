"""Character-level input buffer used by the lexer."""

from typing import Optional


class Buffer:
    """A cursor over an input string that the lexer consumes character by character."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.index = 0

    def current(self) -> Optional[str]:
        """Return the character at the cursor without consuming it, or None at end."""
        if self.index < len(self.text):
            return self.text[self.index]
        return None

    def peek(self, offset: int = 1) -> Optional[str]:
        """Return the character `offset` positions ahead of the cursor, or None."""
        position = self.index + offset
        if 0 <= position < len(self.text):
            return self.text[position]
        return None

    def pop(self) -> Optional[str]:
        """Consume and return the character at the cursor, or None at end."""
        char = self.current()
        if char is not None:
            self.index += 1
        return char

    def has_more(self) -> bool:
        """Return True if unconsumed characters remain."""
        return self.index < len(self.text)

    def position(self) -> int:
        """Return the current cursor position (0-based index)."""
        return self.index
