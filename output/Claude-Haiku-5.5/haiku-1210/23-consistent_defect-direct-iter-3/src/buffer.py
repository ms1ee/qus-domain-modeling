"""A simple cursor over a sequence, used by the lexer and the parser."""


class Buffer:
    """A cursor over a sequence (a string of characters or a list of tokens)."""

    def __init__(self, source):
        self.source = source
        self.index = 0

    def has_next(self):
        """Return True if there is at least one unread item left."""
        return self.index < len(self.source)

    def peek(self, offset=0):
        """Return the item at the current position plus offset, or None."""
        i = self.index + offset
        if 0 <= i < len(self.source):
            return self.source[i]
        return None

    def current(self):
        """Return the item at the current position, or None at the end."""
        return self.peek(0)

    def pop(self):
        """Return the current item and advance the cursor (None at the end)."""
        item = self.current()
        if self.has_next():
            self.index += 1
        return item

    def __repr__(self):
        return f"Buffer(index={self.index}, source={self.source!r})"
