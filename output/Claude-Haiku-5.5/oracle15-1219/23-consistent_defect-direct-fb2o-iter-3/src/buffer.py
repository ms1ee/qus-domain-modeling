"""A simple forward-only cursor over a sequence.

The same class is used both for reading characters from an input string
(lexical analysis) and for reading tokens from a token list (parsing).
"""


class Buffer:
    """Cursor over a sequence of items (a string or a list of tokens)."""

    def __init__(self, items):
        self.items = items
        self.index = 0

    def has_more(self) -> bool:
        """Return True if there are unread items left."""
        return self.index < len(self.items)

    def current(self):
        """Return the next unread item without consuming it, or None if exhausted."""
        if self.has_more():
            return self.items[self.index]
        return None

    def pop(self):
        """Consume and return the next item, or None if exhausted."""
        item = self.current()
        if item is not None:
            self.index += 1
        return item
