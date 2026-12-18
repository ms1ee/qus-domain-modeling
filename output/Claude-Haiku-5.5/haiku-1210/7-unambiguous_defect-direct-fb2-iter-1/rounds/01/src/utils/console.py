"""Small console helpers shared by the command line interfaces."""


def read_input(prompt=""):
    """Read a stripped line from stdin.

    Returns None when input is interrupted (Ctrl-C) or closed (EOF).
    """
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None
