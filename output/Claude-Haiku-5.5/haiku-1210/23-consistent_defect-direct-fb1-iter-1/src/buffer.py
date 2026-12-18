"""A simple cursor over a sequence.

The same class is used for two purposes:
  * over a string, to read characters during lexical analysis;
  * over a list of tokens, to read tokens during syntax analysis.
"""


class Buffer:
    """A forward-only cursor over an indexable sequence."""

    def __init__(self, source):
        self.source = source
        self.index = 0

    def current(self):
        """Return the item at the cursor without consuming it, or None at the end."""
        if self.index < len(self.source):
            return self.source[self.index]
        return None

    def peek(self, offset=1):
        """Return the item `offset` positions ahead of the cursor, or None."""
        i = self.index + offset
        if i < len(self.source):
            return self.source[i]
        return None

    def pop(self):
        """Consume and return the item at the cursor, or None at the end."""
        item = self.current()
        if item is not None:
            self.index += 1
        return item

    def has_more(self):
        """Return True if there are unconsumed items left."""
        return self.index < len(self.source)
