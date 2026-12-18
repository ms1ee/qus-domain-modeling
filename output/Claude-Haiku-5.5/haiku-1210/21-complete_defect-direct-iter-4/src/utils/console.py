"""Terminal helpers: ANSI colors and validated console input."""
import os

RESET = "\033[0m"
RED = "\033[31m"
BLUE = "\033[34m"
GREEN = "\033[32m"


def enable_ansi_colors():
    """Enable ANSI escape sequences on Windows terminals."""
    if os.name == "nt":
        os.system("")


def colorize(text, color=None):
    if not color:
        return text
    return f"{color}{text}{RESET}"


def ask(prompt):
    return input(prompt).strip()


def ask_yes_no(prompt):
    while True:
        answer = ask(prompt).lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter y or n.")


def ask_positive_int(prompt):
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a valid integer.")
            continue
        if value > 0:
            return value
        print("The value must be a positive integer.")
