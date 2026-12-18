"""Shared console helpers: headers, prompts, validated input, tables and menus."""
import getpass

from utils.database import DatabaseError
from utils.logger import log_error
from utils.validators import validator

SEPARATOR = "=" * 64


def print_header(title):
    print("\n" + SEPARATOR)
    print(f" {title}")
    print(SEPARATOR)


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit("\nInput stream closed. Exiting the system.")


def ask_password(prompt):
    try:
        return getpass.getpass(prompt)
    except EOFError:
        raise SystemExit("\nInput stream closed. Exiting the system.")


def ask_valid(prompt, check, optional=False):
    """Prompt until the value passes check(value) -> (ok, error). Blank returns None when optional."""
    while True:
        value = ask(prompt)
        if optional and value == "":
            return None
        ok, error = check(value)
        if ok:
            return value
        print(f"  Invalid input: {error} Please try again.")


def ask_new_password():
    """Ask for a new password twice and return it once valid and confirmed."""
    while True:
        password = ask_password("New password: ")
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"  Invalid input: {error} Please try again.")
            continue
        if ask_password("Confirm password: ") != password:
            print("  Passwords do not match. Please try again.")
            continue
        return password


def confirm_action(message):
    """Critical operations require the user to type 'yes'."""
    return ask(f"{message} Type 'yes' to confirm: ").lower() == "yes"


def print_table(headers, rows):
    if not rows:
        print("  (no records found)")
        return
    texts = [["" if cell is None else str(cell) for cell in row][:len(headers)] for row in rows]
    widths = [len(header) for header in headers]
    for row in texts:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    line_format = "  " + "  ".join("{:<" + str(width) + "}" for width in widths)
    print(line_format.format(*headers))
    print("  " + "  ".join("-" * width for width in widths))
    for row in texts:
        padded = row + [""] * (len(headers) - len(row))
        print(line_format.format(*padded))


def run_menu(title, items, back_label="Back", back_shortcut="b"):
    """Show a menu until the back option is chosen.

    items: list of (number, shortcut, label, handler). Handlers are called without arguments.
    """
    while True:
        print_header(title)
        for number, shortcut, label, _ in items:
            print(f"  [{number}] {label:<36} shortcut: {shortcut}")
        print(f"  [0] {back_label:<36} shortcut: {back_shortcut}")
        choice = ask("Select an option: ").lower()
        if choice in ("0", back_shortcut):
            return
        selected = None
        for item in items:
            if choice in (str(item[0]), item[1]):
                selected = item
                break
        if selected is None:
            print("  Invalid option. Enter a number or a shortcut shown above.")
            continue
        try:
            selected[3]()
        except DatabaseError as exc:
            print(f"  Database error: {exc}")
        except Exception as exc:  # the system must keep running after unexpected errors
            log_error("menu", f"{title}: {exc!r}")
            print("  An unexpected error occurred. The operation was cancelled; the system is still running.")
