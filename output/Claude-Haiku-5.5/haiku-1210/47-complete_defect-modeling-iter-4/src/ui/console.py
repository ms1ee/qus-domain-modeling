"""Console input/output helpers shared by all menus."""
import getpass

from models.book import Book  # noqa: F401  (documents the printed object type)
from services.auth_service import auth_service

CANCEL_COMMAND = "/cancel"


def prompt(label):
    return input(label).strip()


def prompt_password(label):
    try:
        return getpass.getpass(label)
    except Exception:
        return input(label)


def print_error(message):
    print(f"  ! {message}")


def print_message(ok, message):
    print(("[SUCCESS] " if ok else "[FAILED] ") + message)


def print_header(title):
    print()
    print("=" * 72)
    print(title.center(72))
    print("=" * 72)


def ask_valid(label, validate_fn, allow_empty=False):
    """Prompt until the input passes validate_fn. Returns the input, '' for skipped optional input, or None if cancelled."""
    while True:
        raw = prompt(f"{label} (or {CANCEL_COMMAND} to cancel): ")
        if raw.lower() == CANCEL_COMMAND:
            return None
        if raw == "" and allow_empty:
            return ""
        ok, error = validate_fn(raw)
        if ok:
            return raw
        print_error(error)


def confirm(message):
    return prompt(f"{message} [y/N]: ").lower() in ("y", "yes")


def pause():
    prompt("Press Enter to continue...")


def ensure_admin():
    """Return True when the logged-in user is an administrator; otherwise print a permission error."""
    if not auth_service.is_admin():
        print_error("Permission denied: administrator privileges are required.")
        return False
    return True


def print_table(rows, columns):
    """Print rows (dicts) using columns given as (key, title) pairs."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, title in columns:
        width = len(title)
        for row in rows:
            value = row.get(key)
            width = max(width, len("" if value is None else str(value)))
        widths.append(min(width, 30))
    header = " | ".join(title.ljust(width) for (_, title), width in zip(columns, widths))
    print(header)
    print("-" * len(header))
    for row in rows:
        cells = []
        for (key, _), width in zip(columns, widths):
            value = row.get(key)
            text = "" if value is None else str(value)
            cells.append(text[:width].ljust(width))
        print(" | ".join(cells))


BOOK_TABLE_COLUMNS = [
    ("book_id", "Book ID"), ("title", "Title"), ("author", "Author"),
    ("category", "Category"), ("publisher", "Publisher"), ("publish", "Publish Date"),
    ("stock", "Stock"), ("available", "Available"), ("reserved", "Reserved"),
]


def print_books(books):
    rows = [{
        "book_id": b.book_id,
        "title": b.book_name,
        "author": b.author,
        "category": b.category or "-",
        "publisher": b.publisher or "-",
        "publish": b.publish_time or "-",
        "stock": b.num_storage,
        "available": b.num_can_borrow,
        "reserved": b.num_bookinged,
    } for b in books]
    print_table(rows, BOOK_TABLE_COLUMNS)
