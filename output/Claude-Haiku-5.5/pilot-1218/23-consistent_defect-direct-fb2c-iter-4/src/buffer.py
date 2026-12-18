"""A simple cursor over a sequence of items (characters or tokens)."""


class Buffer:
    """Cursor over a sequence. ``current`` and ``peek`` never advance;
    ``pop`` returns the current item and advances. All return None at the end."""

    def __init__(self, items):
        self.items = items
        self.index = 0

    def current(self):
        """Return the item at the cursor, or None if the input is exhausted."""
        if self.index < len(self.items):
            return self.items[self.index]
        return None

    def peek(self, offset=1):
        """Return the item ``offset`` positions ahead of the cursor, or None."""
        i = self.index + offset
        if 0 <= i < len(self.items):
            return self.items[i]
        return None

    def pop(self):
        """Return the item at the cursor and advance past it (None at the end)."""
        item = self.current()
        if item is not None:
            self.index += 1
        return item
