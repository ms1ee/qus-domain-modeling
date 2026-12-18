"""A simple forward-only cursor over a sequence of characters or tokens."""


class Buffer:
    """Cursor over any indexable sequence (a source string or a token list)."""

    def __init__(self, items):
        self.items = items
        self.index = 0

    def has_more(self):
        """Return True if there are unread items left."""
        return self.index < len(self.items)

    def current(self):
        """Return the next unread item without consuming it, or None at the end."""
        if self.has_more():
            return self.items[self.index]
        return None

    def peek(self, offset=1):
        """Return the item at the given offset from the cursor, or None if out of range."""
        i = self.index + offset
        if 0 <= i < len(self.items):
            return self.items[i]
        return None

    def pop(self):
        """Consume and return the next item, or None at the end."""
        if not self.has_more():
            return None
        item = self.items[self.index]
        self.index += 1
        return item
