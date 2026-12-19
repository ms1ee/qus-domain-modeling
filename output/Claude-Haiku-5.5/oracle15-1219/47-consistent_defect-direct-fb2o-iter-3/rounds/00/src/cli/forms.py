"""Reusable input forms with real-time validation."""
import getpass
import sys

from cli.menu import BackRequested, ExitRequested, prompt, prompt_valid
from utils.validators import validator


def read_secret(message) -> str:
    """Read a password without echo when running interactively."""
    try:
        if sys.stdin.isatty():
            raw = getpass.getpass(message)
        else:
            raw = input(message)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()
    if raw.strip().lower() == "back":
        raise BackRequested()
    return raw


def prompt_student_id(message="Student ID: ") -> str:
    return prompt_valid(message, validator.validate_student_id)


def prompt_new_password(message="Password (6-40 characters): ") -> str:
    while True:
        first = prompt_valid(message, validator.validate_password, reader=read_secret)
        second = read_secret("Confirm password: ")
        if first == second:
            return first
        print("  ! Passwords do not match. Please try again.")


def _ask(label, validate, current=None, required=True):
    """Prompt for one field. Blank input keeps the current value (if any) or skips optional fields."""
    hint = f" [{current}]" if current not in (None, "") else ""
    while True:
        raw = prompt(f"  {label}{hint}: ")
        if raw == "":
            if current not in (None, ""):
                return current
            if not required:
                return None
            print("  ! This field is required.")
            continue
        if raw == "-" and not required:
            return None
        valid, error = validate(raw)
        if valid:
            return raw
        print(f"  ! {error}")


def prompt_new_book() -> dict:
    """Collect all book fields for adding a new book (keyword arguments of add_book)."""
    data = {}
    data["book_name"] = _ask("Title (1-30 characters)", validator.validate_book_name)
    data["book_id"] = _ask("Book ID (ISBN recommended)", validator.validate_book_id)
    data["auth"] = _ask("Author (1-20 characters)", validator.validate_author)
    data["category"] = _ask("Category (optional, max 10)", validator.validate_category, required=False)
    data["publisher"] = _ask("Publisher (optional, max 30)", validator.validate_publisher, required=False)
    data["publish_time"] = _ask("Publication date YYYY-MM-DD (optional)", validator.validate_date, required=False)
    data["num_storage"] = int(_ask("Stock quantity", validator.validate_stock))
    return data


def prompt_book_changes(current: dict) -> dict:
    """Collect updated book fields (keyword arguments of update_book). Blank keeps the current value."""
    return {
        "book_name": _ask("Title", validator.validate_book_name, current.get("BookName")),
        "auth": _ask("Author", validator.validate_author, current.get("Auth")),
        "category": _ask("Category (optional, '-' clears)", validator.validate_category,
                         current.get("Category"), required=False),
        "publisher": _ask("Publisher (optional, '-' clears)", validator.validate_publisher,
                          current.get("Publisher"), required=False),
        "publish_time": _ask("Publication date YYYY-MM-DD (optional, '-' clears)", validator.validate_date,
                             current.get("PublishTime"), required=False),
        "num_storage": int(_ask("Stock quantity", validator.validate_stock, current.get("NumStorage"))),
    }
