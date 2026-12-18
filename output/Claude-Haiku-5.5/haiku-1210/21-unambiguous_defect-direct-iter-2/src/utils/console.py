"""Terminal input/output helpers with optional ANSI colors."""

import os


class Console:
    """Simple console wrapper providing colored output and validated input."""

    RESET = "\033[0m"
    COLOR_CODES = {
        "red": "31",
        "green": "32",
        "yellow": "33",
        "blue": "34",
    }

    def __init__(self):
        if os.name == "nt":
            # Enables ANSI escape sequence processing on Windows terminals.
            os.system("")

    def colorize(self, text, color=None):
        """Return text wrapped in the ANSI code for the given color."""
        code = self.COLOR_CODES.get(color) if color else None
        if not code:
            return text
        return f"\033[{code}m{text}{self.RESET}"

    def print(self, text="", color=None):
        """Print text, optionally colored."""
        print(self.colorize(text, color))

    def ask(self, prompt):
        """Read a stripped line of user input."""
        return input(prompt).strip()

    def ask_int(self, prompt, minimum=None, maximum=None):
        """Read an integer within optional bounds, re-asking until valid."""
        while True:
            raw = self.ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                print("Invalid input: please enter an integer.")
                continue
            if minimum is not None and value < minimum:
                print(f"Invalid input: value must be at least {minimum}.")
                continue
            if maximum is not None and value > maximum:
                print(f"Invalid input: value must be at most {maximum}.")
                continue
            return value

    def ask_yes_no(self, prompt):
        """Read a yes/no answer, re-asking until valid."""
        while True:
            answer = self.ask(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter 'y' or 'n'.")
