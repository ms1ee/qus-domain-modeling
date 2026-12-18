"""A simple cursor over a sequence of items (characters or tokens)."""


class Buffer:
    """Cursor over a sequence. Used for characters by the lexer and tokens by the parser."""

    def __init__(self, items):
        self.items = items
        self.index = 0

    def has_more(self):
        """Return True if there are unread items."""
        return self.index < len(self.items)

    def current(self):
        """Return the current item without consuming it, or None at the end."""
        if self.index < len(self.items):
            return self.items[self.index]
        return None

    def peek(self, offset=1):
        """Return the item `offset` positions ahead of the current one, or None."""
        i = self.index + offset
        if 0 <= i < len(self.items):
            return self.items[i]
        return None

    def pop(self):
        """Consume and return the current item, or None at the end."""
        item = self.current()
        if item is not None:
            self.index += 1
        return item
