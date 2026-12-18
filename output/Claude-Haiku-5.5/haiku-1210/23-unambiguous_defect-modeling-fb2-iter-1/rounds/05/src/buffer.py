"""Source buffer used by the lexer: holds the text and the read position."""


class Buffer:
    """Holds source text and tracks the lexer's position within it."""

    def __init__(self, text=""):
        self.text = text
        self.position = 0
        # The most recently produced token (None at the start of input).
        self.previous = None

    def __repr__(self):
        return f"Buffer({self.text!r}, position={self.position})"
