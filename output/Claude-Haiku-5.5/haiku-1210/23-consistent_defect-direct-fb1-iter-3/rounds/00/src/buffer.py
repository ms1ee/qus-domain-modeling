"""A simple cursor over a sequence of items, used by the lexer and parser."""


class Buffer:
    """Cursor over a sequence of items (characters or tokens)."""

    def __init__(self, items):
        self._items = list(items)
        self._index = 0

    def has_next(self):
        """Return True if there is an unread item left."""
        return self._index < len(self._items)

    def current(self):
        """Return the next unread item without consuming it, or None at the end."""
        if self.has_next():
            return self._items[self._index]
        return None

    def peek(self, offset=1):
        """Return the item at the given offset from the cursor, or None if out of range."""
        i = self._index + offset
        if 0 <= i < len(self._items):
            return self._items[i]
        return None

    def pop(self):
        """Consume and return the next unread item, or None at the end."""
        item = self.current()
        if self.has_next():
            self._index += 1
        return item
