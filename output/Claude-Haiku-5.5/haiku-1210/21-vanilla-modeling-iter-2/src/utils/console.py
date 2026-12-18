"""Console input and output helpers."""


def prompt(text: str = "") -> str:
    """Read a line of input and strip surrounding whitespace."""
    return input(text).strip()


def prompt_int(text: str, minimum: int | None = None, maximum: int | None = None) -> int:
    """Prompt until a valid integer within the optional bounds is entered."""
    while True:
        raw = prompt(text)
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


def prompt_yes_no(text: str) -> bool:
    """Prompt until a yes/no answer is entered."""
    while True:
        answer = prompt(text).lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer 'y' or 'n'.")


def print_header(title: str):
    """Print a section header."""
    print()
    print("=" * 60)
    print(title)
    print("=" * 60)
