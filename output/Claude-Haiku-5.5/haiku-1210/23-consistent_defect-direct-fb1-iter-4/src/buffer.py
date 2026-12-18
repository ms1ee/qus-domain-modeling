"""A simple cursor over an indexable sequence.

The same class is used both for reading characters from a source string
(lexical analysis) and for reading tokens from a token list (syntax analysis).
"""


class Buffer:
    """Cursor over a sequence (a string or a list of tokens)."""

    def __init__(self, source):
        self.source = source
        self.index = 0

    def current(self):
        """Return the item at the cursor without advancing, or None at the end."""
        if self.index < len(self.source):
            return self.source[self.index]
        return None

    def pop(self):
        """Return the item at the cursor and advance; return None at the end."""
        item = self.current()
        if item is not None:
            self.index += 1
        return item

    def has_more(self):
        """Return True if the cursor has not reached the end of the sequence."""
        return self.index < len(self.source)

    def __repr__(self):
        return f"Buffer(index={self.index}, source={self.source!r})"
