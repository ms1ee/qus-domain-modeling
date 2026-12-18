"""A simple cursor over a sequence of items (characters or tokens)."""


class Buffer:
    """Cursor over a sequence. ``current()`` returns None when exhausted."""

    def __init__(self, items):
        self.items = items
        self.index = 0

    def current(self):
        """Return the item at the cursor without consuming it, or None."""
        if self.index < len(self.items):
            return self.items[self.index]
        return None

    def peek(self, offset=1):
        """Return the item ``offset`` positions ahead of the cursor, or None."""
        i = self.index + offset
        if 0 <= i < len(self.items):
            return self.items[i]
        return None

    def pop(self):
        """Consume and return the item at the cursor, or None if exhausted."""
        item = self.current()
        if item is not None:
            self.index += 1
        return item

    def has_more(self):
        """Return True if unconsumed items remain."""
        return self.index < len(self.items)
