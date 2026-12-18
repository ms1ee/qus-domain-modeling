"""Shared command-line helpers: input handling, menus, tables and confirmations."""
import getpass

from services.auth_service import auth_service
from utils.logger import log_error

EXIT = "exit"
MAX_CELL_WIDTH = 28

BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Published"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]

USER_COLUMNS = [
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("Role", "Role"),
    ("tel", "Contact"),
    ("CreateTime", "Created"),
]


def read_line(message, hide=False):
    """Read one line of input. Exits cleanly when input is closed."""
    try:
        if hide:
            return getpass.getpass(message)
        return input(message)
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Exiting safely.")
        raise SystemExit(0)


def prompt(message):
    return read_line(message).strip()


def prompt_valid(label, validate, optional=False, hide=False):
    """Ask until the value passes validate. Returns the value, '' for skipped optional fields, or None when cancelled."""
    hint = " (Enter to skip)" if optional else ""
    while True:
        raw = read_line(f"{label}{hint}: ", hide=hide)
        value = raw if hide else raw.strip()
        if not hide and value.lower() == "cancel":
            return None
        if optional and value == "":
            return ""
        ok, error = validate(value)
        if ok:
            return value
        print(f"  Invalid input: {error} Please try again (or type 'cancel').")


def prompt_update(label, validate, hide=False):
    """Ask for a new value. Returns None to keep the current value, '' to clear it, or the new value."""
    suffix = "" if hide else ", '-' to clear"
    while True:
        raw = read_line(f"{label} [Enter to keep{suffix}]: ", hide=hide)
        if not hide:
            raw = raw.strip()
        if raw == "":
            return None
        if raw == "-" and not hide:
            return ""
        ok, error = validate(raw)
        if ok:
            return raw
        print(f"  Invalid input: {error}")


def confirm(message):
    """Ask a yes/no question. Only 'y' or 'yes' confirms; anything else cancels."""
    answer = prompt(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def print_header(title):
    print(f"\n--- {title} ---")


def print_key_value(pairs):
    for key, value in pairs:
        print(f"  {str(key) + ':':<26} {value}")


def pause():
    read_line("Press Enter to continue...")


def show_result(ok, message):
    """Print a success or error message and wait for the user to acknowledge it."""
    tag = "[OK]" if ok else "[ERROR]"
    print(f"  {tag} {message}")
    pause()


def _cell(value):
    text = "" if value is None else str(value)
    text = text.replace("\n", " ")
    return text if len(text) <= MAX_CELL_WIDTH else text[:MAX_CELL_WIDTH - 3] + "..."


def print_table(rows, columns):
    """Print rows as a text table. columns is a list of (key, header) tuples."""
    if not rows:
        print("  (no records)")
        return
    headers = [label for _, label in columns]
    data = [[_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = [max([len(headers[i])] + [len(r[i]) for r in data]) for i in range(len(headers))]
    print("  " + " | ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("  " + "-+-".join("-" * w for w in widths))
    for cells in data:
        print("  " + " | ".join(c.ljust(w) for c, w in zip(cells, widths)))
    print(f"  Total: {len(rows)} record(s)")


class Menu:
    """A numbered, shortcut-enabled command menu.

    items: list of (key, shortcut, label, handler). A handler may return EXIT to
    close every menu and quit the program. role: None, 'user' (logged in) or 'admin'.
    """

    def __init__(self, title, items, back_text="Back to previous menu", role=None):
        self.title = title
        self.items = items
        self.back_text = back_text
        self.role = role

    def _check_access(self):
        if self.role == "admin" and not auth_service.is_admin():
            print("  Access denied: administrator privileges are required.")
            return False
        if self.role == "user" and not auth_service.is_logged_in():
            print("  Access denied: please log in first.")
            return False
        return True

    def show(self):
        print(f"\n==== {self.title} ====")
        for key, shortcut, label, _ in self.items:
            print(f"  {key:>2}. {label:<36} [{shortcut}]")
        if self.back_text:
            print(f"   0. {self.back_text:<36} [back]")
        print("  Type '?' to list shortcut keys.")

    def show_shortcuts(self):
        print("  Shortcut keys for this menu:")
        for key, shortcut, label, _ in self.items:
            print(f"    {shortcut:<8} -> {label}")
        if self.back_text:
            print("    back     -> " + self.back_text)

    def run(self):
        if not self._check_access():
            return None
        while True:
            self.show()
            choice = prompt("Choose an option: ").lower()
            if not choice:
                continue
            if choice == "?":
                self.show_shortcuts()
                continue
            if self.back_text and choice in ("0", "back"):
                return None
            for key, shortcut, _label, handler in self.items:
                if choice in (key, shortcut):
                    try:
                        result = handler()
                    except Exception as exc:  # keep the program running on unexpected errors
                        log_error(f"menu '{self.title}'", repr(exc))
                        print("  An unexpected error occurred. The operation was cancelled; the system is still running.")
                        result = None
                    if result == EXIT:
                        return EXIT
                    break
            else:
                print("  Unknown option. Enter a number or shortcut key, or '?' for help.")
