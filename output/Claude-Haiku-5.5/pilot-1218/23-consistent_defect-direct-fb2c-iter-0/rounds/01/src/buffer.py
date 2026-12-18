"""A simple cursor over a sequence of items (characters or tokens)."""


class Buffer:
    """Cursor over an indexable sequence.

    Used by the lexer to walk over the characters of an input string and by
    the parser to walk over the list of tokens.
    """

    def __init__(self, items):
        self._items = items
        self._index = 0

    def current(self):
        """Return the item at the front of the buffer, or None if exhausted."""
        return self.peek(0)

    def peek(self, offset=0):
        """Return the item `offset` positions ahead of the front, or None."""
        i = self._index + offset
        if 0 <= i < len(self._items):
            return self._items[i]
        return None

    def remove_front(self):
        """Consume and return the item at the front (None if exhausted)."""
        item = self.current()
        if self._index < len(self._items):
            self._index += 1
        return item

    def __repr__(self):
        return f"Buffer({self._items[self._index:]!r})"
