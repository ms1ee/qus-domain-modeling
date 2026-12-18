"""A simple cursor over a sequence of items (characters or tokens)."""


class Buffer:
    """Cursor over a sequence of items.

    Used both for reading characters (in the lexer) and for reading
    tokens (in the parser).
    """

    def __init__(self, items):
        self.items = list(items)
        self.index = 0

    def current(self):
        """Return the item at the cursor, or None if the buffer is exhausted."""
        if self.index < len(self.items):
            return self.items[self.index]
        return None

    def peek(self, offset=1):
        """Return the item `offset` positions ahead of the cursor, or None."""
        idx = self.index + offset
        if 0 <= idx < len(self.items):
            return self.items[idx]
        return None

    def pop(self):
        """Consume and return the item at the cursor (None if exhausted)."""
        item = self.current()
        if item is not None or self.index < len(self.items):
            self.index += 1
        return item

    def has_more(self):
        """Return True if there are unconsumed items left."""
        return self.index < len(self.items)
