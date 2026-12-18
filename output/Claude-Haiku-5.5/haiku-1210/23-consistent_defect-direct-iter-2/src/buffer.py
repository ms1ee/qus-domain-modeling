"""A simple peekable buffer over any indexable sequence."""


class Buffer:
    """Sequential reader over a sequence (a string of characters or a list of tokens)."""

    def __init__(self, items=()):
        self._items = list(items)
        self._index = 0

    def peek(self, offset: int = 0):
        """Return the item at the current position plus offset, or None if out of range."""
        i = self._index + offset
        if 0 <= i < len(self._items):
            return self._items[i]
        return None

    def current(self):
        """Return the current item without consuming it, or None at the end."""
        return self.peek(0)

    def pop(self):
        """Consume and return the current item, or None at the end."""
        item = self.current()
        if item is not None:
            self._index += 1
        return item

    def has_more(self) -> bool:
        """Return True if there are unconsumed items left."""
        return self._index < len(self._items)

    def __repr__(self):
        return f"Buffer({self._items[self._index:]!r})"
