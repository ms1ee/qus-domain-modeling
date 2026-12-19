"""Error reporting helpers."""

USAGE_MESSAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  Decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input  Path to the matrix data file (TXT space-separated or CSV comma-separated;\n"
    "           lines starting with '#' are comments)"
)


class ErrorHandler:
    """Provides usage instructions and formatted error messages."""

    def __init__(self, usageMessage=USAGE_MESSAGE):
        self.usage_message = usageMessage

    def format_error(self, message):
        return f"Error: {message}"
