"""A simple cursor over a sequence of items (characters or tokens)."""


class Buffer:
    """Sequential reader over a sequence.

    The buffer is used both for character-level tokenization (items are
    characters of a string) and for token-level parsing (items are tokens).
    """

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

    def has_more(self):
        """Return True if unconsumed items remain."""
        return self.index < len(self.items)

    def __repr__(self):
        return f"Buffer({self.items[self.index:]!r})"
