"""Console input/output helpers."""
import getpass

from utils.validators import validator  # noqa: F401  (re-exported for convenience)


class ExitRequested(Exception):
    """Raised when input is closed or the user asks to leave the program."""


def print_header(title):
    print("\n" + "=" * 72)
    print(f" {title}")
    print("=" * 72)


def print_section(title):
    print(f"\n--- {title} ---")


def print_success(message):
    print(f"[OK] {message}")


def print_error(message):
    print(f"[ERROR] {message}")


def print_info(message):
    print(f"[INFO] {message}")


def ask(prompt):
    """Read a stripped line of text from the user."""
    try:
        return input(f"{prompt}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()


def ask_password(prompt):
    """Read a password without echoing it (falls back to visible input)."""
    try:
        return getpass.getpass(f"{prompt}: ")
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()
    except Exception:
        try:
            return input(f"{prompt} (visible): ")
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitRequested()


def ask_validated(label, check, optional=False, allow_cancel=True):
    """Ask until the value passes check. Returns the value, '' if skipped, or None if cancelled."""
    hint = ""
    if optional:
        hint += " (Enter to skip)"
    if allow_cancel:
        hint += " ['b' to cancel]"
    while True:
        value = ask(f"{label}{hint}")
        if allow_cancel and value.lower() == "b":
            return None
        if optional and value == "":
            return ""
        ok, err = check(value)
        if ok:
            return value
        print_error(err)


def ask_secret_validated(label, check):
    """Ask for a password until it passes check."""
    while True:
        value = ask_password(label)
        ok, err = check(value)
        if ok:
            return value
        print_error(err)


def confirm(message):
    """Ask for explicit confirmation of a critical action."""
    answer = ask(f"{message} Type 'yes' to confirm, anything else cancels")
    return answer.lower() in ("y", "yes")


def pause():
    ask("Press Enter to continue")


def _fit(value, width):
    text = "-" if value is None or value == "" else str(value)
    if len(text) > width:
        return text[: width - 1] + "~"
    return text.ljust(width)


def print_books(books):
    if not books:
        print_info("No books found.")
        return
    header = f"{'Book ID':<14}{'Title':<26}{'Author':<14}{'Category':<11}{'Stock':>6}{'Avail':>7}{'Resv':>6}"
    print(header)
    print("-" * len(header))
    for b in books:
        print(
            f"{_fit(b.bookId, 14)}{_fit(b.bookName, 26)}{_fit(b.author, 14)}"
            f"{_fit(b.category, 11)}{b.numStorage:>6}{b.numCanBorrow:>7}{b.numBookinged:>6}"
        )


def print_book_detail(book):
    rows = [
        ("Book ID", book.bookId),
        ("Title", book.bookName),
        ("Author", book.author),
        ("Category", book.category),
        ("Publisher", book.publisher),
        ("Publish date", book.publishTime),
        ("Total stock", book.numStorage),
        ("Available", book.numCanBorrow),
        ("Reservations", book.numBookinged),
    ]
    for label, value in rows:
        shown = "-" if value is None or value == "" else value
        print(f"  {label:<14}: {shown}")


def print_users(users):
    if not users:
        print_info("No users found.")
        return
    header = f"{'Student ID':<14}{'Name':<22}{'Role':<16}{'Contact':<26}{'Created':<20}"
    print(header)
    print("-" * len(header))
    for u in users:
        print(
            f"{_fit(u.studentId, 14)}{_fit(u.name, 22)}{_fit(u.role_name, 16)}"
            f"{_fit(u.tel, 26)}{_fit(u.createTime, 20)}"
        )


def print_user_detail(user):
    print(f"  Student ID    : {user.studentId}")
    print(f"  Name          : {user.name}")
    print(f"  Role          : {user.role_name}")
    print(f"  Contact       : {user.tel or '-'}")
    print(f"  Created       : {user.createTime or '-'}")
    print(f"  Updated       : {user.updateTime or '-'}")
