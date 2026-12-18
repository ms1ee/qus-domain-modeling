"""A simple cursor-based buffer used by the lexer and the parser."""


class Buffer:
    """Wraps a sequence (a string of characters or a list of tokens) with a read cursor."""

    def __init__(self, items):
        self.items = items
        self.index = 0

    def peek(self, offset=0):
        """Return the item at the cursor plus offset without consuming it, or None."""
        position = self.index + offset
        if 0 <= position < len(self.items):
            return self.items[position]
        return None

    def current(self):
        """Return the next item without consuming it, or None if exhausted."""
        return self.peek(0)

    def pop(self):
        """Consume and return the next item, or None if exhausted."""
        item = self.current()
        if item is not None:
            self.index += 1
        return item

    def has_next(self):
        """Return True if at least one item remains."""
        return self.index < len(self.items)

    def __len__(self):
        return max(0, len(self.items) - self.index)

    def __repr__(self):
        return f"Buffer(index={self.index}, remaining={len(self)})"
