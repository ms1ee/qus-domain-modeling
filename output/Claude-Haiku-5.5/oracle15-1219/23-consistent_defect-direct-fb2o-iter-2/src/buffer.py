"""A simple cursor over a sequence, used by the lexer and the parser."""


class Buffer:
    """Holds an input sequence (a string of characters or a list of tokens)
    and a cursor position that can be inspected and advanced."""

    def __init__(self, input_sequence):
        self.input_sequence = input_sequence
        self.index = 0

    def current(self):
        """Return the element at the cursor, or None if the buffer is exhausted."""
        if self.index < len(self.input_sequence):
            return self.input_sequence[self.index]
        return None

    def peek(self, n=1):
        """Return the element n positions ahead of the cursor, or None."""
        position = self.index + n
        if 0 <= position < len(self.input_sequence):
            return self.input_sequence[position]
        return None

    def pop(self):
        """Return the element at the cursor and advance past it.
        Returns None (without advancing) if the buffer is exhausted."""
        value = self.current()
        if value is not None:
            self.index += 1
        return value
