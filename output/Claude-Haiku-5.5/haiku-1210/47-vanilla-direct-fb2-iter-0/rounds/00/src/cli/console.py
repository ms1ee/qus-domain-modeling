"""Console input and output helpers."""
import getpass

from utils.validators import validator  # noqa: F401  (kept for convenience of callers)

CANCEL_TOKEN = "/cancel"
MAX_CELL_WIDTH = 32
LINE_WIDTH = 64


class CancelOperation(Exception):
    """Raised when the user types /cancel at a prompt."""


def read_line(prompt=""):
    return input(prompt)


def print_title(title):
    print("\n" + "=" * LINE_WIDTH)
    print(title.center(LINE_WIDTH).rstrip())
    print("=" * LINE_WIDTH)


def print_section(title):
    print(f"\n--- {title} ---")


def print_info(message):
    print(message)


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def ask_text(prompt, validate=None, optional=False):
    """Ask for a line of text. Validates it, supports /cancel and optional empty answers."""
    while True:
        raw = read_line(f"{prompt}: ").strip()
        if raw.lower() == CANCEL_TOKEN:
            raise CancelOperation()
        if raw == "" and optional:
            return None
        if validate is not None:
            ok, error = validate(raw)
            if not ok:
                print_error(error)
                continue
        return raw


def ask_password(prompt, validate=None, confirm=False, optional=False):
    """Ask for a password without echo. Returns None when optional and left empty."""
    while True:
        password = getpass.getpass(f"{prompt}: ")
        if optional and password == "":
            return None
        if validate is not None:
            ok, error = validate(password)
            if not ok:
                print_error(error)
                continue
        if confirm:
            again = getpass.getpass("Confirm password: ")
            if again != password:
                print_error("Passwords do not match. Please try again.")
                continue
        return password


def ask_int(prompt, minimum=1, maximum=None):
    while True:
        raw = read_line(f"{prompt}: ").strip()
        if raw.lower() == CANCEL_TOKEN:
            raise CancelOperation()
        if not raw.isdigit():
            print_error("Please enter a whole number.")
            continue
        value = int(raw)
        if value < minimum or (maximum is not None and value > maximum):
            print_error(f"Please enter a number between {minimum} and {maximum if maximum else 'any'}.")
            continue
        return value


def confirm(prompt):
    """Ask a yes/no question. Returns True for yes."""
    while True:
        answer = read_line(f"{prompt} [y/n]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print_error("Please answer 'y' or 'n'.")


def pause():
    read_line("\nPress Enter to continue...")


def _cell(value):
    if value is None:
        return "-"
    text = str(value)
    if len(text) > MAX_CELL_WIDTH:
        return text[:MAX_CELL_WIDTH - 3] + "..."
    return text


def print_table(headers, rows):
    if not rows:
        print_info("(no records)")
        return
    table = [[_cell(value) for value in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in table:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    row_format = "  ".join(f"{{:<{width}}}" for width in widths)
    print(row_format.format(*[str(header) for header in headers]))
    print("  ".join("-" * width for width in widths))
    for row in table:
        print(row_format.format(*row))


def print_book_table(books):
    headers = ["Book ID", "Title", "Author", "Category", "Publisher", "Publish date",
               "Stock", "Available", "Reserved"]
    rows = [[b["BookId"], b["BookName"], b["Auth"], b["Category"], b["Publisher"],
             b["PublishTime"], b["NumStorage"], b["NumCanBorrow"], b["NumBookinged"]] for b in books]
    print_table(headers, rows)
    print_info(f"Total: {len(books)} book(s)")


def print_book_details(book):
    labels = [
        ("Book ID", "BookId"), ("Title", "BookName"), ("Author", "Auth"),
        ("Category", "Category"), ("Publisher", "Publisher"), ("Publish date", "PublishTime"),
        ("Stock", "NumStorage"), ("Available", "NumCanBorrow"), ("Reserved", "NumBookinged"),
    ]
    for label, key in labels:
        value = book.get(key)
        print_info(f"  {label:<13}: {'-' if value is None else value}")
