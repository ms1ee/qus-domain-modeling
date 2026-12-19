"""Error types used by the toolkit."""


class ValidationError(Exception):
    """Raised for invalid user input; carries usage instructions."""

    def __init__(self, message, usage_instructions=""):
        super().__init__(message)
        self.message = message
        self.usage_instructions = usage_instructions

    def __str__(self):
        return self.message
