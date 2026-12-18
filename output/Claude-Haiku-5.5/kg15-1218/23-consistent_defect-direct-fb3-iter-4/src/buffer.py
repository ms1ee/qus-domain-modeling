"""A simple cursor over a sequence of items (characters or tokens)."""


class Buffer:
    """Cursor over a sequence. Works for strings (characters) and token lists."""

    def __init__(self, items):
        self.items = list(items)
        self.index = 0

    def has_more(self):
        """Return True if there are unread items left."""
        return self.index < len(self.items)

    def current(self):
        """Return the next unread item without consuming it, or None if exhausted."""
        if self.index < len(self.items):
            return self.items[self.index]
        return None

    def peek(self, offset=1):
        """Return the item `offset` positions ahead of the cursor, or None."""
        i = self.index + offset
        if 0 <= i < len(self.items):
            return self.items[i]
        return None

    def pop(self):
        """Consume and return the next item, or None if exhausted."""
        if self.index >= len(self.items):
            return None
        item = self.items[self.index]
        self.index += 1
        return item
