"""Console helpers: colored output and validated user input."""

COLOR_CODES = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
}
RESET_CODE = "\033[0m"


def colorize(text, color=None):
    """Wrap text in ANSI color codes. Unknown or None color returns plain text."""
    if color not in COLOR_CODES:
        return text
    return f"{COLOR_CODES[color]}{text}{RESET_CODE}"


def print_header(title):
    line = "=" * max(len(title) + 4, 30)
    print(line)
    print(f"  {title}")
    print(line)


def prompt(message):
    return input(message).strip()


def prompt_int(message, minimum=None, maximum=None):
    while True:
        raw = prompt(message)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter an integer.")
            continue
        if minimum is not None and value < minimum:
            print(f"Value must be at least {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"Value must be at most {maximum}.")
            continue
        return value


def prompt_yes_no(message):
    while True:
        answer = prompt(message).lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer y or n.")
