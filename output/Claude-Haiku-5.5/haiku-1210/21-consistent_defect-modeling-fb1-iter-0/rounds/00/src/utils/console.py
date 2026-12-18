"""Console helpers: colours and validated user input."""

import sys

_COLOR_CODES = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
}
_RESET = "\033[0m"


def supports_color():
    return sys.stdout.isatty()


def colorize(text, color=None):
    """Wrap text in ANSI colour codes when the terminal supports them."""
    if color is None or color not in _COLOR_CODES or not supports_color():
        return text
    return f"{_COLOR_CODES[color]}{text}{_RESET}"


def print_header(title):
    line = "=" * max(len(title), 40)
    print(line)
    print(title)
    print(line)


def ask(prompt):
    return input(prompt).strip()


def ask_int(prompt, minimum=1):
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter an integer.")
            continue
        if value < minimum:
            print(f"Value must be at least {minimum}.")
            continue
        return value


def ask_yes_no(prompt, default=None):
    suffix = {True: " [Y/n]: ", False: " [y/N]: ", None: " [y/n]: "}[default]
    while True:
        raw = ask(prompt + suffix).lower()
        if raw == "" and default is not None:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")


def ask_choice(prompt, options):
    """options: dict mapping user input -> returned value."""
    while True:
        raw = ask(prompt).lower()
        if raw in options:
            return options[raw]
        print("Invalid choice, please try again.")
