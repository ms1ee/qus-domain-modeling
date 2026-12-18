"""Error representation for PyCombinator."""


class PyCombinatorError(Exception):
    """An error with type, message and source location."""

    def __init__(self, errorType, message, line=0, column=0):
        super().__init__(message)
        self.errorType = errorType
        self.message = message
        self.line = line
        self.column = column

    def __str__(self):
        location = ""
        if self.line or self.column:
            location = f" (第{self.line}行, 第{self.column}列)"
        return f"[{self.errorType}] {self.message}{location}"
