"""Console input helpers shared by the menus and the battle modules."""


def read_input(prompt=""):
    """Read a line from standard input and strip surrounding whitespace.

    EOFError and KeyboardInterrupt are propagated to the caller so that
    the caller can save state and exit gracefully.
    """
    return input(prompt).strip()


def print_error(message):
    """Print a formatted error message."""
    print(f"[错误] {message}")
