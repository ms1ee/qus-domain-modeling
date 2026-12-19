"""Console helpers: colored output and validated user input."""

ANSI_CODES = {
    "red": "\033[91m",
    "blue": "\033[94m",
    "green": "\033[92m",
}
ANSI_RESET = "\033[0m"


def colorize(text, color):
    """Wrap text with an ANSI color code. Unknown colors (e.g. 'default') leave text unchanged."""
    code = ANSI_CODES.get(color)
    if code is None:
        return text
    return f"{code}{text}{ANSI_RESET}"


def ask(prompt):
    return input(prompt).strip()


def ask_int(prompt, minimum=None, maximum=None):
    while True:
        text = ask(prompt)
        try:
            value = int(text)
        except ValueError:
            print("Please enter a valid integer.")
            continue
        if minimum is not None and value < minimum:
            print(f"Value must be at least {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"Value must be at most {maximum}.")
            continue
        return value


def ask_choice(prompt, valid_choices):
    while True:
        text = ask(prompt)
        if text in valid_choices:
            return text
        print(f"Invalid choice. Valid options: {', '.join(valid_choices)}")


def ask_yes_no(prompt):
    while True:
        text = ask(f"{prompt} (y/n): ").lower()
        if text in ("y", "yes"):
            return True
        if text in ("n", "no"):
            return False
        print("Please enter y or n.")


def print_title(title):
    line = "=" * max(len(title) + 8, 20)
    print(line)
    print(f"    {title}")
    print(line)
