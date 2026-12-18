"""ANSI terminal color helpers."""

ANSI_CODES = {
    "red": "31",
    "blue": "34",
    "green": "32",
}

RESET = "\033[0m"


def colorize(text, color):
    """Wrap text with an ANSI color. Unknown colors (e.g. 'default') return plain text."""
    code = ANSI_CODES.get(color)
    if code is None:
        return text
    return f"\033[{code}m{text}{RESET}"
