"""Custom exception types shared across the toolkit."""

USAGE_INSTRUCTIONS = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   Decomposition algorithm: LU, QR, HR, GR or URV\n"
    "  --input FILE_PATH   Path to a whitespace-separated matrix text file\n"
    "                      (lines starting with '#' are comments, blank lines are ignored)"
)


class ValidationError(Exception):
    """Raised when command-line parameters are invalid."""

    def __init__(self, message, usage_instructions=USAGE_INSTRUCTIONS):
        super().__init__(message)
        self.message = message
        self.usage_instructions = usage_instructions


class FileError(Exception):
    """Raised when a matrix data file cannot be read, written or parsed."""

    def __init__(self, file_path, message):
        super().__init__(f"{file_path}: {message}")
        self.file_path = file_path
        self.message = message
