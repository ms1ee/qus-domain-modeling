"""A simple sequence buffer with a movable cursor, used by the lexer and parser."""


class Buffer:
    """Holds a sequence of items and consumes them from the front.

    The same class is used for the character stream consumed by the lexer
    and for the token stream consumed by the parser.
    """

    def __init__(self, items):
        self.items = list(items)
        self.index = 0

    def has_more(self):
        """Return True if there are unconsumed items left."""
        return self.index < len(self.items)

    def current(self):
        """Return the next unconsumed item without consuming it, or None at the end."""
        if self.has_more():
            return self.items[self.index]
        return None

    def peek(self, offset=1):
        """Return the item `offset` positions ahead of the cursor, or None if out of range."""
        position = self.index + offset
        if 0 <= position < len(self.items):
            return self.items[position]
        return None

    def pop(self):
        """Consume and return the next item.

        Raises IndexError if the buffer is exhausted.
        """
        if not self.has_more():
            raise IndexError("Buffer is exhausted")
        item = self.items[self.index]
        self.index += 1
        return item

    def __len__(self):
        return len(self.items) - self.index

    def __repr__(self):
        return f"Buffer({self.items[self.index:]!r})"
