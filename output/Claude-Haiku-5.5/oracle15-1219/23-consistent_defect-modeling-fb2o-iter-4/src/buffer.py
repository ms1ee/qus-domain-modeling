"""Token buffer used by the reader (parser) to walk a token sequence."""


class Buffer:
    """A cursor over a list of tokens.

    Each token may optionally carry the source column where it starts, which
    is used to report the location of syntax errors.
    """

    def __init__(self, tokens, positions=None):
        self.tokens = list(tokens)
        if positions is None:
            self.positions = [0] * len(self.tokens)
        else:
            self.positions = list(positions)
        self.index = 0

    def has_more(self):
        """Return True if there are unread tokens left."""
        return self.index < len(self.tokens)

    def current(self):
        """Return the next unread token without consuming it, or None."""
        if self.has_more():
            return self.tokens[self.index]
        return None

    def pop(self):
        """Consume and return the next token.

        Raises SyntaxError("Incomplete expression") if no tokens remain.
        """
        if not self.has_more():
            raise SyntaxError("Incomplete expression")
        token = self.tokens[self.index]
        self.index += 1
        return token

    def column(self):
        """Return the 1-based source column of the current position."""
        if self.index < len(self.positions):
            return self.positions[self.index] + 1
        if self.positions:
            return self.positions[-1] + 2
        return 1

    def __len__(self):
        return len(self.tokens) - self.index

    def __repr__(self):
        return f"Buffer({self.tokens!r}, index={self.index})"
