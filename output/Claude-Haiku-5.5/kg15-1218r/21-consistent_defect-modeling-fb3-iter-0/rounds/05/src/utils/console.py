"""Terminal helpers: colored text and validated user input."""

RESET = "\033[0m"

COLOR_CODES = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
    "default": "",
}


def colorize(text: str, color: str) -> str:
    """Wrap text in the ANSI color code for the given color name."""
    code = COLOR_CODES.get(color, "")
    if not code:
        return text
    return f"{code}{text}{RESET}"


def prompt(message: str) -> str:
    """Read a stripped line from the user; exit cleanly on end of input."""
    try:
        return input(message).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def prompt_int(message: str, minimum=None, maximum=None) -> int:
    """Prompt until the user enters an integer within the optional bounds."""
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


def prompt_yes_no(message: str) -> bool:
    """Prompt until the user answers y/n."""
    while True:
        raw = prompt(message).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please enter y or n.")


def print_title(text: str) -> None:
    """Print a section title."""
    print(f"\n=== {text} ===")
