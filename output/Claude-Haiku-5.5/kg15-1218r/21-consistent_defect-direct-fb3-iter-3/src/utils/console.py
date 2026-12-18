"""Console helpers: ANSI colors and safe interactive input."""

import os

RESET = "\033[0m"
RED = "\033[31m"
GREEN = "\033[32m"
BLUE = "\033[34m"


def enable_ansi():
    """Enable ANSI escape sequences on Windows terminals."""
    if os.name == "nt":
        os.system("")


def colorize(text, color):
    """Wrap text with an ANSI color code. A None color leaves text unchanged."""
    if not color:
        return text
    return f"{color}{text}{RESET}"


def ask(prompt, input_func=input):
    """Read a stripped line of user input."""
    return input_func(prompt).strip()


def ask_int(prompt, minimum=1, input_func=input):
    """Read an integer that is at least `minimum`, re-prompting on invalid input."""
    while True:
        raw = ask(prompt, input_func)
        try:
            value = int(raw)
        except ValueError:
            print("Invalid input: please enter an integer.")
            continue
        if value < minimum:
            print(f"Invalid input: value must be at least {minimum}.")
            continue
        return value


def ask_yes_no(prompt, input_func=input):
    """Read a yes/no answer and return a boolean."""
    while True:
        raw = ask(prompt + " (y/n): ", input_func).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")
