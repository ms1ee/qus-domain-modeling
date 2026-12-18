"""A simple token buffer used by the reader."""


class Buffer:
    """A cursor over a list of tokens.

    current() returns the token at the cursor without consuming it, or None
    when the buffer is exhausted. pop() consumes and returns the current token,
    or None when the buffer is exhausted.
    """

    def __init__(self, tokens):
        self._tokens = list(tokens)
        self._index = 0

    def current(self):
        if self._index < len(self._tokens):
            return self._tokens[self._index]
        return None

    def pop(self):
        if self._index >= len(self._tokens):
            return None
        token = self._tokens[self._index]
        self._index += 1
        return token

    def has_more(self):
        return self._index < len(self._tokens)

    def __repr__(self):
        return f"Buffer({self._tokens!r}, index={self._index})"
