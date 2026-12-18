"""Error reporting with usage instructions."""

import sys


class ErrorHandler:
    """Carries an error message together with usage instructions."""

    def __init__(self, message, usage_instructions=""):
        self.message = message
        self.usage_instructions = usage_instructions

    def report(self, stream=None):
        stream = stream if stream is not None else sys.stderr
        print(f"Error: {self.message}", file=stream)
        if self.usage_instructions:
            print(self.usage_instructions, file=stream, end="" if self.usage_instructions.endswith("\n") else "\n")
