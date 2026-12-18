"""Console helpers shared by all interactive modules."""


def safe_input(prompt=""):
    """Read a line from standard input.

    Returns the entered text, or None when the input stream is closed (EOF).
    KeyboardInterrupt is intentionally propagated to the caller.
    """
    try:
        return input(prompt)
    except EOFError:
        return None
