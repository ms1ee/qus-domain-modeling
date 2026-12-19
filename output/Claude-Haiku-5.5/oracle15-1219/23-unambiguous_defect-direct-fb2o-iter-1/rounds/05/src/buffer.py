"""A simple token buffer used by the reader."""


class Buffer:
    """Holds a sequence of tokens and tracks the current read position.

    The buffer may be created from an iterable of tokens, or directly from a
    source string, in which case the string is tokenized first.
    """

    def __init__(self, tokens=()):
        if isinstance(tokens, str):
            # Imported here to avoid a circular import at module load time.
            from src.reader import tokenize

            tokens = tokenize(tokens)
        self.tokens = list(tokens)
        self.index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unread token without consuming it, or None if exhausted."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next unread token, or None if exhausted."""
        token = self.current()
        if self.has_more():
            self.index += 1
        return token
