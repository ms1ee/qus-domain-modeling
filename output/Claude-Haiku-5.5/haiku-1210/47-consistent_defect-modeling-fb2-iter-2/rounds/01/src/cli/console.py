"""Shared console helpers: prompts, validation loops, messages and tables."""
import getpass

CANCEL_TOKEN = "/back"


def ask(prompt=""):
    """Read a line of input. Closing the input stream exits the program cleanly."""
    try:
        return input(prompt)
    except EOFError:
        print("\nInput stream closed. Exiting.")
        raise SystemExit(0)


def read_secret(prompt=""):
    """Read a hidden password input."""
    try:
        return getpass.getpass(prompt)
    except EOFError:
        print("\nInput stream closed. Exiting.")
        raise SystemExit(0)


def print_header(title):
    line = "=" * 64
    print(f"\n{line}\n {title}\n{line}")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


def pause():
    ask("Press Enter to continue...")


def confirm(question):
    """Ask a yes/no question. Only 'y' or 'yes' confirm."""
    answer = ask(f"{question} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def ask_field(label, validate, optional=False):
    """Prompt until the input is valid.

    Returns the stripped text, '' for skipped optional fields, or None when cancelled.
    """
    while True:
        text = ask(f"{label}: ").strip()
        if text.lower() == CANCEL_TOKEN:
            return None
        if optional and text == "":
            return ""
        ok, error = validate(text)
        if ok:
            return text
        print_error(error)


def ask_secret_field(label, validate, optional=False):
    """Prompt for a hidden value until it is valid. Returns None when cancelled."""
    while True:
        raw = read_secret(f"{label}: ")
        if raw.strip().lower() == CANCEL_TOKEN:
            return None
        if optional and raw == "":
            return ""
        ok, error = validate(raw)
        if ok:
            return raw
        print_error(error)


def ask_new_password():
    """Prompt for a new password twice. Returns the password or None when cancelled."""
    from utils.validators import validator
    while True:
        password = ask_secret_field("Password (6-40 characters)", validator.validate_password)
        if password is None:
            return None
        again = read_secret("Confirm password: ")
        if again != password:
            print_error("Passwords do not match. Please try again.")
            continue
        return password


def print_table(rows, columns):
    """Print a list of mappings as a text table. columns is a list of (key, title)."""
    if not rows:
        print("  (no records)")
        return

    def _fmt(value):
        return "" if value is None else str(value)

    widths = [len(title) for _, title in columns]
    table = []
    for row in rows:
        cells = [_fmt(row.get(key)) for key, _ in columns]
        table.append(cells)
        for index, cell in enumerate(cells):
            widths[index] = min(max(widths[index], len(cell)), 40)

    def _cut(text, width):
        return text if len(text) <= width else text[: max(width - 3, 0)] + "..."

    header = " | ".join(title.ljust(widths[i]) for i, (_, title) in enumerate(columns))
    print("  " + header)
    print("  " + "-" * len(header))
    for cells in table:
        line = " | ".join(_cut(cells[i], widths[i]).ljust(widths[i]) for i in range(len(columns)))
        print("  " + line)
