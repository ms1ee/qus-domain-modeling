"""Token buffer used by the reader (parser)."""


class Buffer:
    """A sequence of tokens with a cursor.

    current() returns the token under the cursor without consuming it,
    or None when the cursor is past the last token.
    pop() consumes and returns the current token, or None at the end.
    """

    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.index = 0

    def current(self):
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return None

    def pop(self):
        token = self.current()
        if token is not None:
            self.index += 1
        return token

    def __repr__(self):
        return f"Buffer({self.tokens!r}, index={self.index})"
