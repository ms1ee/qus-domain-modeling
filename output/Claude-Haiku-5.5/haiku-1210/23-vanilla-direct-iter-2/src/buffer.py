"""A simple forward-only buffer over a sequence of items (characters or tokens)."""


class Buffer:
    """Sequential reader over a sequence.

    Used for lexing a source string character by character and for parsing a
    list of tokens token by token.
    """

    def __init__(self, items, source=None):
        self._items = items
        self._index = 0
        # Original source text, used for error location reporting (optional).
        self.source = source

    @property
    def index(self):
        """Current position inside the underlying sequence."""
        return self._index

    def has_more(self):
        """Return True if there is at least one unread item left."""
        return self._index < len(self._items)

    def current(self):
        """Return the next unread item without consuming it, or None at the end."""
        if self.has_more():
            return self._items[self._index]
        return None

    def peek(self, offset=1):
        """Return the item `offset` positions ahead of the current one, or None."""
        i = self._index + offset
        if 0 <= i < len(self._items):
            return self._items[i]
        return None

    def pop(self):
        """Consume and return the next unread item, or None at the end."""
        if not self.has_more():
            return None
        item = self._items[self._index]
        self._index += 1
        return item
