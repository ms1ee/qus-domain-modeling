"""A simple forward-only cursor over a sequence.

The same class is used by the lexer (over a string of characters) and by the
parser (over a list of tokens).
"""


class Buffer:
    """Cursor over a sequence of items (characters or tokens)."""

    def __init__(self, source):
        self.source = source
        self.index = 0

    def has_more(self):
        """Return True if there are unread items left."""
        return self.index < len(self.source)

    def current(self):
        """Return the next unread item without consuming it, or None at the end."""
        if self.has_more():
            return self.source[self.index]
        return None

    def peek(self, offset=1):
        """Return the item `offset` positions ahead of the cursor, or None."""
        position = self.index + offset
        if 0 <= position < len(self.source):
            return self.source[position]
        return None

    def pop(self):
        """Consume and return the next unread item."""
        if not self.has_more():
            raise IndexError("pop from exhausted buffer")
        item = self.source[self.index]
        self.index += 1
        return item
