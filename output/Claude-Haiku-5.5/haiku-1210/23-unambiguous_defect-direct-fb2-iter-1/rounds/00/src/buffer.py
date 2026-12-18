"""A simple cursor-based buffer used by the lexer and the parser."""


class Buffer:
    """A forward-only cursor over a sequence of items (characters or tokens)."""

    def __init__(self, items):
        self.items = list(items)
        self.index = 0

    def has_more(self):
        """Return True if there are unread items left."""
        return self.index < len(self.items)

    def current(self):
        """Return the next unread item without consuming it, or None at the end."""
        if self.index < len(self.items):
            return self.items[self.index]
        return None

    def peek(self, offset=0):
        """Return the item `offset` positions ahead of the cursor, or None."""
        position = self.index + offset
        if 0 <= position < len(self.items):
            return self.items[position]
        return None

    def pop(self):
        """Consume and return the next unread item, or None at the end."""
        item = self.current()
        if self.index < len(self.items):
            self.index += 1
        return item
