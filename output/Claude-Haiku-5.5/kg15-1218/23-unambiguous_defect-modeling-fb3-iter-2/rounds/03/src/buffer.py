"""A simple forward-only buffer used by the lexer and the parser."""


class Buffer:
    """Forward-only buffer over a sequence of items.

    Items are consumed one at a time with ``pop``; ``current`` peeks at the
    next item without consuming it. Both return ``None`` when exhausted.
    """

    def __init__(self, items=()):
        self._items = list(items)
        self._index = 0

    def has_more(self):
        """Return True if there is at least one unconsumed item."""
        return self._index < len(self._items)

    def current(self):
        """Return the next item without consuming it, or None if exhausted."""
        if self.has_more():
            return self._items[self._index]
        return None

    def peek(self, offset=1):
        """Return the item `offset` positions ahead of the current one, or None."""
        idx = self._index + offset
        if 0 <= idx < len(self._items):
            return self._items[idx]
        return None

    def pop(self):
        """Consume and return the next item, or None if exhausted."""
        if not self.has_more():
            return None
        item = self._items[self._index]
        self._index += 1
        return item

    def __repr__(self):
        return f"Buffer({self._items[self._index:]!r})"
