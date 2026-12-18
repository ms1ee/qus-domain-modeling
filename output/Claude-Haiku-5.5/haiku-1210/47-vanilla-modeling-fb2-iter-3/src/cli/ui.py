"""Console helpers shared by all menus."""
import getpass

from utils.validators import validator

CANCEL_WORD = "/cancel"


class CancelInput(Exception):
    """Raised when the user types /cancel to abandon the current action."""


def print_header(title: str) -> None:
    print("\n" + "=" * 64)
    print(title)
    print("=" * 64)


def print_error(message: str) -> None:
    print(f"[ERROR] {message}")


def print_success(message: str) -> None:
    print(f"[OK] {message}")


def print_info(message: str) -> None:
    print(f"[INFO] {message}")


def report(ok: bool, message: str) -> None:
    if ok:
        print_success(message)
    else:
        print_error(message)


def ask(prompt: str, allow_empty: bool = False) -> str:
    while True:
        raw = input(f"{prompt}: ").strip()
        if raw.lower() == CANCEL_WORD:
            raise CancelInput()
        if raw or allow_empty:
            return raw
        print_error("This field cannot be empty (type /cancel to go back).")


def ask_validated(prompt: str, check, optional: bool = False) -> str:
    """Re-prompt until the value passes the validator. Optional blank input returns ''."""
    while True:
        raw = ask(prompt, allow_empty=optional)
        if not raw and optional:
            return ""
        ok, message = check(raw)
        if ok:
            return raw
        print_error(message)


def ask_optional_update(prompt: str, check) -> str | None:
    """None = keep current value; '' = clear (enter '-'); otherwise a validated new value."""
    while True:
        raw = ask(f"{prompt} (blank = keep, '-' = clear)", allow_empty=True)
        if raw == "":
            return None
        if raw == "-":
            return ""
        ok, message = check(raw)
        if ok:
            return raw
        print_error(message)


def ask_password(prompt: str) -> str:
    return getpass.getpass(f"{prompt}: ")


def ask_new_password() -> str:
    while True:
        password = ask_password("Password (6-32 characters)")
        ok, message = validator.validate_password(password)
        if not ok:
            print_error(message)
            continue
        if ask_password("Confirm password") != password:
            print_error("The passwords do not match. Please try again.")
            continue
        return password


def prompt_new_user_details() -> tuple[str, str, str, str | None]:
    """Collect the four basic registration items: student ID, name, password, contact."""
    sid = ask_validated("Student ID (letters/digits, max 20)", validator.validate_student_id)
    name = ask_validated("Name", validator.validate_name)
    password = ask_new_password()
    tel = ask_validated("Contact (phone or email, optional)", validator.validate_tel, optional=True)
    return sid, name, password, (tel or None)


def confirm(question: str) -> bool:
    raw = input(f"{question} [y/N]: ").strip().lower()
    return raw in ("y", "yes")


def choose(title: str, options: list[tuple[str, str]], allow_back: bool = True) -> int | None:
    """Show a numbered menu. Accepts numbers or shortcut letters. Returns index or None for back."""
    print_header(title)
    for number, (shortcut, label) in enumerate(options, start=1):
        print(f"  {number}. {label:<38} [{shortcut}]")
    if allow_back:
        print("  0. Back                                   [b]")
    while True:
        raw = input("Select an option: ").strip().lower()
        if allow_back and raw in ("0", "b"):
            return None
        for index, (shortcut, _label) in enumerate(options):
            if raw == str(index + 1) or raw == shortcut:
                return index
        print_error("Invalid option. Use a number or the shortcut key shown in the menu.")


def pause() -> None:
    input("Press Enter to continue...")


def print_table(headers: list[str], rows: list[list]) -> None:
    if not rows:
        print("(no records)")
        return
    cells = [["-" if value is None or value == "" else str(value) for value in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in cells:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(value))
    line = " | ".join(header.ljust(widths[i]) for i, header in enumerate(headers))
    print(line)
    print("-" * len(line))
    for row in cells:
        print(" | ".join(value.ljust(widths[i]) for i, value in enumerate(row)))


def print_books(books) -> None:
    headers = ["Book ID", "Title", "Author", "Category", "Publisher", "Published",
               "Stock", "Available", "Reserved"]
    rows = [[b.book_id, b.title, b.author, b.category, b.publisher, b.publish_time,
             b.stock_quantity, b.available_quantity, b.reserved_quantity] for b in books]
    print_table(headers, rows)


def print_loans(loans) -> None:
    headers = ["Title", "Book ID", "Student ID", "Borrowed", "Due", "Returned", "Status"]
    rows = []
    for loan in loans:
        if loan.booking_state > 0:
            status = f"RESERVED #{loan.booking_state}"
        elif loan.borrow_status == 1:
            status = "OVERDUE" if loan.is_overdue() else "ON LOAN"
        else:
            status = "RETURNED"
        due = loan.due_date().isoformat() if loan.borrow_status == 1 and loan.due_date() else None
        rows.append([loan.title or loan.book_id, loan.book_id, loan.student_id,
                     loan.borrow_time if loan.booking_state == 0 else None,
                     due, loan.return_time, status])
    print_table(headers, rows)
