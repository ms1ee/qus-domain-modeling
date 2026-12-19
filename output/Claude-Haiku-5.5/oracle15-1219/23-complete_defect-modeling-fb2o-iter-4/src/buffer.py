"""A simple cursor over a sequence of characters or tokens."""


class Buffer:
    """Sequential reader over a sequence (a string or a list of tokens)."""

    def __init__(self, items):
        self.items = items
        self.index = 0

    def peek(self, offset=0):
        """Return the item at the current index plus offset, or None at the end."""
        i = self.index + offset
        if 0 <= i < len(self.items):
            return self.items[i]
        return None

    def current(self):
        """Return the current item without consuming it, or None at the end."""
        return self.peek(0)

    def pop(self):
        """Consume and return the current item, or None at the end."""
        value = self.peek(0)
        if value is not None:
            self.index += 1
        return value

    def has_more(self):
        """Return True if there are unread items left."""
        return self.index < len(self.items)
