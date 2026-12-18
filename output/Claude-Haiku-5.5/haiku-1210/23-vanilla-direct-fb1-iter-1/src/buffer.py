"""A simple cursor over a sequence of characters or tokens."""


class Buffer:
    """Cursor over a sequence. current() returns None when exhausted."""

    def __init__(self, source):
        self.source = source
        self.index = 0

    def current(self):
        """Return the item at the cursor, or None if the sequence is exhausted."""
        if self.index < len(self.source):
            return self.source[self.index]
        return None

    def pop(self):
        """Return the item at the cursor and advance past it (None if exhausted)."""
        item = self.current()
        if item is not None:
            self.index += 1
        return item
