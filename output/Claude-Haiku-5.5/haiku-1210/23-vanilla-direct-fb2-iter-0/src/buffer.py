"""A simple cursor over a sequence of characters or tokens."""


class Buffer:
    """Cursor over an indexable sequence (a string or a list of tokens)."""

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

    def pop(self):
        """Consume and return the next item, or None at the end."""
        item = self.current()
        if item is not None:
            self.index += 1
        return item
