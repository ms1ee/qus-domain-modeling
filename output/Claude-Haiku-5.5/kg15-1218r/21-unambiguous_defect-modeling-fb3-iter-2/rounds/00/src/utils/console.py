"""Terminal helpers: ANSI colors and validated user input."""

RESET = "\033[0m"
_ANSI_COLORS = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
    "yellow": "\033[33m",
}


def colorize(text, color=None):
    """Wrap text in an ANSI color code. Unknown or None colors leave text unchanged."""
    code = _ANSI_COLORS.get(color)
    if code is None:
        return text
    return f"{code}{text}{RESET}"


def ask(prompt):
    """Read a stripped line from standard input."""
    return input(prompt).strip()


def ask_int(prompt, minimum=1):
    """Ask repeatedly until the user enters an integer >= minimum."""
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print(colorize("Please enter a valid integer.", "red"))
            continue
        if value < minimum:
            print(colorize(f"Value must be at least {minimum}.", "red"))
            continue
        return value


def ask_yes_no(prompt):
    """Ask repeatedly until the user answers y/n."""
    while True:
        raw = ask(prompt).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print(colorize("Please enter y or n.", "red"))


def ask_choice(prompt, choices):
    """Ask repeatedly until the user enters one of the allowed choices."""
    while True:
        raw = ask(prompt)
        if raw in choices:
            return raw
        print(colorize(f"Invalid choice. Allowed: {', '.join(choices)}", "red"))
