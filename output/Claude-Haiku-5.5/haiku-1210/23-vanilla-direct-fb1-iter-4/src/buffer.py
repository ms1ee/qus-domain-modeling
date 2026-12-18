"""A simple cursor over a sequence (a string of characters or a list of tokens)."""


class Buffer:
    """Cursor-based wrapper around an indexable sequence."""

    def __init__(self, source):
        self.source = source
        self.index = 0

    def peek(self, offset=0):
        """Return the item at the current index plus offset, or None if out of range."""
        i = self.index + offset
        if 0 <= i < len(self.source):
            return self.source[i]
        return None

    def current(self):
        """Return the current item without consuming it, or None at the end."""
        return self.peek(0)

    def pop(self):
        """Consume and return the current item, or None at the end."""
        value = self.current()
        if value is not None:
            self.index += 1
        return value

    def __repr__(self):
        return f"Buffer(index={self.index}, source={self.source!r})"
