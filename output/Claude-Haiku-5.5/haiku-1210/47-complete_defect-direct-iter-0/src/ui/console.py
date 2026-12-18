"""Shared console helpers: menus, prompts, confirmations, tables and help text."""
import getpass
from dataclasses import dataclass
from typing import Callable, Optional

from utils.database import DatabaseError
from utils.logger import log_error

CANCEL_TOKEN = "/back"
LINE = "=" * 70
THIN = "-" * 70
MAX_INPUT_LENGTH = 255


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    action: Callable[[], Optional[bool]]


class Menu:
    """Numbered menu with letter shortcuts. An action returning True closes the menu."""

    def __init__(self, title, items, allow_back=True):
        self.title = title
        self.items = items
        self.allow_back = allow_back

    def show(self):
        print(f"\n{LINE}\n{self.title}\n{LINE}")
        for item in self.items:
            print(f"  [{item.key}] {item.label:<36} (shortcut: {item.shortcut})")
        if self.allow_back:
            print(f"  [0] {'Back to previous menu':<36} (shortcut: back)")
        print("  Type ? for help.")

    def run(self):
        while True:
            self.show()
            choice = input("Select an option: ").strip().lower()
            if choice == "?":
                show_help()
                continue
            if self.allow_back and choice in ("0", "back"):
                return
            item = self._find(choice)
            if item is None:
                print("Invalid option. Choose a number or shortcut shown in the menu.")
                continue
            try:
                result = item.action()
            except DatabaseError as exc:
                print(f"Database error: {exc}")
                result = None
            except EOFError:
                raise
            except Exception as exc:  # keep the program running on unexpected failures
                log_error("menu", f"{self.title}: {exc!r}")
                print("An unexpected error occurred. The operation was cancelled; the system is still running.")
                result = None
            if result is True:
                return

    def _find(self, choice):
        for item in self.items:
            if choice in (item.key.lower(), item.shortcut.lower()):
                return item
        return None


def ask(label, validate=None, optional=False, secret=False):
    """Prompt for a value. Returns the text, "" for a skipped optional field, or None when cancelled."""
    reader = getpass.getpass if secret else input
    hint = " (Enter to skip)" if optional else ""
    while True:
        raw = reader(f"{label}{hint} [type {CANCEL_TOKEN} to cancel]: ").strip()
        if raw.lower() == CANCEL_TOKEN:
            return None
        if not raw:
            if optional:
                return ""
            print("Error: this field cannot be empty.")
            continue
        if len(raw) > MAX_INPUT_LENGTH:
            print("Error: input is too long.")
            continue
        if validate is not None:
            ok, message = validate(raw)
            if not ok:
                print(f"Invalid input: {message}")
                continue
        return raw


def confirm(question):
    return input(f"{question} [y/N]: ").strip().lower() in ("y", "yes")


def pause():
    input("Press Enter to continue...")


def _cut(text, width):
    text = "" if text is None else str(text)
    return text if len(text) <= width else text[: width - 3] + "..."


def print_book_table(books):
    if not books:
        print("No matching books found.")
        return
    header = f"{'Book ID':<14}{'Title':<30}{'Author':<16}{'Category':<12}{'Stock':>6}{'Avail':>7}{'Queue':>7}"
    print(header)
    print(THIN)
    for book in books:
        print(f"{_cut(book.book_id, 13):<14}{_cut(book.book_name, 29):<30}{_cut(book.auth, 15):<16}"
              f"{_cut(book.category or '-', 11):<12}{book.num_storage:>6}{book.num_can_borrow:>7}"
              f"{book.num_booking:>7}")
    print(f"Total: {len(books)} book(s)")


def print_book_detail(book):
    print(THIN)
    rows = [
        ("Title", book.book_name),
        ("Book ID", book.book_id),
        ("Author", book.auth),
        ("Category", book.category or "-"),
        ("Publisher", book.publisher or "-"),
        ("Publication date", book.publish_time or "-"),
        ("Stock quantity", book.num_storage),
        ("Available to borrow", book.num_can_borrow),
        ("Reservations in queue", book.num_booking),
    ]
    for label, value in rows:
        print(f"  {label:<22}: {value}")
    print(THIN)


def print_loan_list(title, loans):
    print(f"\n-- {title} ({len(loans)}) --")
    if not loans:
        print("  (none)")
        return
    for loan in loans:
        name = _cut(loan.book_name or "?", 30)
        if loan.is_active:
            due = loan.due_date.isoformat() if loan.due_date else "-"
            extra = f"borrowed {loan.borrow_time}, due {due}"
            if loan.is_overdue:
                extra += "  ** OVERDUE **"
        elif loan.is_reservation:
            extra = f"reserved {loan.borrow_time}, queue number {loan.booking_state}"
        else:
            extra = f"borrowed {loan.borrow_time}, returned {loan.return_time}"
        print(f"  {loan.book_id:<14} {name:<31} {extra}")


INPUT_HELP = """INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 letters or digits only; cannot be empty.
  Name       : 1-20 characters; letters (Chinese or English), digits, spaces, '.', apostrophe, '-'.
  Password   : cannot be empty; stored only as an MD5 hash.
  Contact    : optional, 1-30 characters, phone number or e-mail address.
  Book ID    : 1-30 characters; letters, digits and '-' (ISBN recommended); must be unique.
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Dates      : YYYY-MM-DD, e.g. 2024-03-15.
  Quantities : whole numbers, zero or greater.
  Cancel     : type /back at any prompt to abandon the current action.
  Files      : JSON (list of records) or CSV (header row) with BookName, BookId, Auth,
               Category, Publisher, PublishTime, NumStorage (books) or StudentId, Name,
               Password, tel, IsAdmin (users)."""

FUNCTION_HELP = """FUNCTION DESCRIPTIONS
  Regular users : borrow books (max 5 at a time, 30-day loan period), return books,
                  reserve out-of-stock books (queue numbers), cancel reservations,
                  view borrowing history, search books and query book status.
  Administrators: user management (CRUD and role changes), book management (CRUD,
                  search, status, import/export), circulation management (active loans,
                  reservation queues, borrow/return on behalf of a user), system statistics
                  with charts (PNG files in data/charts), data import/export, backup and
                  restore (data/backup) and system information."""

SHORTCUT_HELP = """SHORTCUT KEYS AND NAVIGATION
  Each menu entry has a number and a letter shortcut; either can be typed.
  0 or back : return to the previous menu.
  ?         : show this help from any menu.
  /back     : cancel the current input prompt.
  Ctrl+C    : exit the system immediately.
  Passwords are hidden while typing."""


def show_help():
    topics = {
        "1": ("Input format instructions", INPUT_HELP),
        "2": ("Function descriptions", FUNCTION_HELP),
        "3": ("Shortcut keys and navigation", SHORTCUT_HELP),
    }
    print(f"\n{LINE}\nHELP\n{LINE}")
    for key, (title, _) in topics.items():
        print(f"  [{key}] {title}")
    print("  [0] Back")
    choice = input("Select a help topic: ").strip()
    if choice in topics:
        print()
        print(topics[choice][1])
        pause()
