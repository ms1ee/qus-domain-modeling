"""Console I/O helpers and a reusable multi-option menu."""

import getpass
from dataclasses import dataclass
from typing import Callable

from utils.logger import log_error

CANCEL_TOKEN = "!"
BACK_KEYS = ("0", "back")
HELP_KEY = "?"
WIDTH = 74


class CancelInput(Exception):
    """Raised when the user types the cancel token to abort the current action."""


@dataclass
class MenuItem:
    key: str
    shortcut: str
    label: str
    action: Callable


def print_title(title):
    print("=" * WIDTH)
    print(title.center(WIDTH).rstrip())
    print("=" * WIDTH)


def print_section(title):
    print(f"\n--- {title} ---")


def print_result(ok, message):
    print(f"\n  [{'SUCCESS' if ok else 'FAILED'}] {message}")


def read_input(prompt):
    """Read one line. Raises CancelInput when the user types '!'. EOFError propagates."""
    text = input(prompt).strip()
    if text == CANCEL_TOKEN:
        raise CancelInput()
    return text


def ask(prompt, check=None, optional=False):
    """Prompt until a valid value is entered. Returns '' for an empty optional answer."""
    while True:
        text = read_input(prompt)
        if not text:
            if optional:
                return ""
            print("  Input cannot be empty. Try again (or ! to cancel).")
            continue
        if check is not None:
            ok, error = check(text)
            if not ok:
                print(f"  Invalid input: {error}")
                continue
        return text


def ask_password(prompt, check=None, optional=False):
    """Prompt for a password without echoing it. Does not strip the value."""
    while True:
        value = getpass.getpass(prompt)
        if value.strip() == CANCEL_TOKEN:
            raise CancelInput()
        if value == "" and optional:
            return ""
        if check is not None:
            ok, error = check(value)
            if not ok:
                print(f"  Invalid input: {error}")
                continue
        return value


def confirm(message):
    """Ask for explicit confirmation of a critical action."""
    answer = read_input(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    try:
        input("\nPress Enter to continue...")
    except EOFError:
        pass


def _cut(text, width):
    text = "-" if text in (None, "") else str(text)
    return text if len(text) <= width else text[: width - 2] + ".."


def print_book_table(books):
    if not books:
        print("  No books found.")
        return
    header = (f"{'Book ID':<16}{'Title':<26}{'Author':<14}{'Category':<11}"
              f"{'Publisher':<16}{'Stock':>6}{'Avail':>7}{'Resv':>6}")
    print(header)
    print("-" * len(header))
    for book in books:
        print(f"{_cut(book.book_id, 15):<16}{_cut(book.title, 25):<26}{_cut(book.author, 13):<14}"
              f"{_cut(book.category, 10):<11}{_cut(book.publisher, 15):<16}"
              f"{book.num_storage:>6}{book.num_can_borrow:>7}{book.num_booked:>6}")


def print_book_detail(book):
    print(f"  Book ID        : {book.book_id}")
    print(f"  Title          : {book.title}")
    print(f"  Author         : {book.author}")
    print(f"  Category       : {book.category or '-'}")
    print(f"  Publisher      : {book.publisher or '-'}")
    print(f"  Publish date   : {book.publish_time or '-'}")
    print(f"  Stock          : {book.num_storage}")
    print(f"  Available      : {book.num_can_borrow}")
    print(f"  On loan        : {book.num_on_loan}")
    print(f"  Reservations   : {book.num_booked}")


def print_loan_table(loans):
    if not loans:
        print("  No records found.")
        return
    header = (f"{'Student ID':<13}{'Book ID':<16}{'Title':<24}{'Start':<12}"
              f"{'Due':<12}{'Returned':<12}{'Status':<22}")
    print(header)
    print("-" * len(header))
    for loan in loans:
        due = loan.due_date if loan.is_borrowed else "-"
        print(f"{_cut(loan.student_id, 12):<13}{_cut(loan.book_id, 15):<16}{_cut(loan.title, 23):<24}"
              f"{loan.borrow_time or '-':<12}{due or '-':<12}{loan.return_time or '-':<12}"
              f"{loan.status:<22}")


def print_user_table(users):
    if not users:
        print("  No users found.")
        return
    header = f"{'Student ID':<14}{'Name':<22}{'Role':<16}{'Contact':<26}{'Created':<20}"
    print(header)
    print("-" * len(header))
    for user in users:
        print(f"{_cut(user.student_id, 13):<14}{_cut(user.name, 21):<22}{user.role_name:<16}"
              f"{_cut(user.contact, 25):<26}{_cut(user.create_time, 19):<20}")


class Menu:
    """A numbered menu with shortcut letters, '0' to go back and '?' for help.

    show() returns None when the user goes back, or 'exit' when the user chooses to exit the system.
    """

    def __init__(self, title, items, footer_label="Back", help_func=None):
        self.title = title
        self.items = items
        self.footer_label = footer_label
        self.help_func = help_func

    def _render(self):
        print()
        print_title(self.title)
        for item in self.items:
            print(f"  [{item.key:>2}] {item.label:<34} (shortcut: {item.shortcut})")
        if self.footer_label:
            print(f"  [ 0] {self.footer_label}")
        print(f"  [ ?] Help")
        print(f"Tip: enter the number or shortcut letter. Type ! to cancel an action.")

    def _find(self, choice):
        for item in self.items:
            if choice == item.key or choice == item.shortcut.lower():
                return item
        return None

    def show(self):
        while True:
            self._render()
            choice = read_input("Select an option: ").lower()
            if choice in BACK_KEYS:
                return None
            if choice == HELP_KEY:
                if self.help_func is not None:
                    self.help_func()
                else:
                    print("  No help is available for this menu.")
                continue
            item = self._find(choice)
            if item is None:
                print("  Invalid option. Enter a number, a shortcut letter, 0 or ?.")
                continue
            try:
                result = item.action()
            except CancelInput:
                print("\n  Action cancelled.")
                continue
            except EOFError:
                raise
            except Exception as exc:  # last-line protection: the program must not crash
                log_error(f"menu:{self.title}", f"{type(exc).__name__}: {exc}")
                print("\n  An unexpected error occurred. It has been logged; the system is still running.")
                continue
            if result == "exit":
                return "exit"
