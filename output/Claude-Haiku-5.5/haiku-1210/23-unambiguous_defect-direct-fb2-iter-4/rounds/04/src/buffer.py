"""A simple cursor over a sequence, used by the lexer and the parser."""


class Buffer:
    """A cursor over a sequence of items.

    Used with characters by the lexer and with tokens by the parser.
    current() returns None when the sequence is exhausted.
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
        """Return the item `offset` positions after the cursor, or None if out of range."""
        position = self.index + offset
        if 0 <= position < len(self.items):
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
