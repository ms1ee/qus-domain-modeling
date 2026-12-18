"""A simple cursor over a sequence of items, used by the lexer and parser."""


class Buffer:
    """Cursor-based buffer over a sequence of items (characters or tokens)."""

    def __init__(self, items):
        self.items = list(items)
        self.index = 0

    def current(self):
        """Return the item at the cursor without consuming it, or None at the end."""
        if self.index < len(self.items):
            return self.items[self.index]
        return None

    def peek(self, offset=1):
        """Return the item `offset` positions ahead of the cursor, or None."""
        position = self.index + offset
        if position < len(self.items):
            return self.items[position]
        return None

    def pop(self):
        """Consume and return the item at the cursor, or None at the end."""
        item = self.current()
        if item is not None:
            self.index += 1
        return item

    def exhausted(self):
        """Return True when every item has been consumed."""
        return self.index >= len(self.items)
