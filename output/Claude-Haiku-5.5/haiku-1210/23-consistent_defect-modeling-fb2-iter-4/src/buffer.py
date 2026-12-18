"""Character buffer used by the lexer."""

from typing import Optional


class Buffer:
    """A simple cursor over an input string."""

    def __init__(self, source: str):
        self.source = source
        self.position = 0

    def current(self) -> Optional[str]:
        """Return the character at the cursor, or None at the end of input."""
        return self.peek(0)

    def peek(self, offset: int = 0) -> Optional[str]:
        """Return the character at cursor + offset, or None if out of range."""
        index = self.position + offset
        if 0 <= index < len(self.source):
            return self.source[index]
        return None

    def pop(self) -> Optional[str]:
        """Consume and return the character at the cursor (None at the end)."""
        char = self.current()
        if char is not None:
            self.position += 1
        return char

    def has_more(self) -> bool:
        """Return True if there are unread characters left."""
        return self.position < len(self.source)
