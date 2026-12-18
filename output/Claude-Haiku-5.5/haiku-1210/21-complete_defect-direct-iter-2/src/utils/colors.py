"""ANSI terminal color helpers."""

RESET = "\033[0m"
RED = "\033[31m"
GREEN = "\033[32m"
BLUE = "\033[34m"
BOLD = "\033[1m"


def colorize(text, color):
    """Wrap text in the given ANSI color; a falsy color returns the default-colored text."""
    if not color:
        return text
    return f"{color}{text}{RESET}"
