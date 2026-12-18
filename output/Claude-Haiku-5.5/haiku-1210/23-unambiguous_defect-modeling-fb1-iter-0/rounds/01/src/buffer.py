"""A simple cursor over a sequence of items (characters or tokens)."""


class Buffer:
    """Cursor-based buffer used by the lexer (over characters) and the parser (over tokens)."""

    def __init__(self, items):
        self._items = items
        self._index = 0

    def current(self):
        """Return the item at the cursor without advancing, or None at the end."""
        if self._index < len(self._items):
            return self._items[self._index]
        return None

    def peek(self, offset=1):
        """Return the item `offset` positions ahead of the cursor, or None if absent."""
        index = self._index + offset
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def pop(self):
        """Return the item at the cursor and advance past it; returns None at the end."""
        item = self.current()
        if item is not None:
            self._index += 1
        return item

    def has_more(self):
        """Return True if there are unconsumed items left."""
        return self._index < len(self._items)

    def position(self):
        """Return the current cursor index."""
        return self._index
