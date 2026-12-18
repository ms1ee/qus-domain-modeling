"""A cursor over a sequence of tokens, used by the parser."""


class Buffer:
    """Holds tokens and a cursor pointing at the next token to read.

    Accepts either a source string (which is tokenized) or an iterable of tokens.
    """

    def __init__(self, source=()):
        if isinstance(source, str):
            from src.reader import tokenize  # local import avoids a circular import
            self.tokens = tokenize(source)
        else:
            self.tokens = list(source)
        self.index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unread token without consuming it, or None if exhausted."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def advance(self):
        """Consume and return the next token. Caller must ensure has_more() is True."""
        token = self.tokens[self.index]
        self.index += 1
        return token

    def pop(self):
        """Alias of advance()."""
        return self.advance()
