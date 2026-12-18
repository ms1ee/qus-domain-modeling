"""Shared presentation helpers and interactive flows used by several menus."""

from dataclasses import asdict

from cli.console import ask_valid, print_section, print_table
from services.user_service import user_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("bookId", "Book ID"), ("bookName", "Title"), ("author", "Author"),
    ("category", "Category"), ("publisher", "Publisher"), ("publishTime", "Published"),
    ("numStorage", "Stock"), ("numCanBorrow", "Available"), ("numBookinged", "Reserved"),
]
USER_COLUMNS = [
    ("studentId", "Student ID"), ("name", "Name"), ("role", "Role"),
    ("tel", "Contact"), ("createTime", "Created"),
]
RECORD_COLUMNS = [
    ("recordId", "Rec#"), ("bookId", "Book ID"), ("bookName", "Title"),
    ("borrowTime", "Borrowed"), ("returnTime", "Returned"), ("dueDate", "Due"), ("status", "Status"),
]


def report(ok: bool, message: str) -> None:
    print(f"  [OK] {message}" if ok else f"  [FAILED] {message}")


def cancelled() -> None:
    print("  Operation cancelled.")


def print_books(books) -> None:
    print_table([asdict(book) for book in books], BOOK_COLUMNS)


def print_users(users) -> None:
    rows = [{
        "studentId": u.studentId,
        "name": u.name,
        "role": "Administrator" if u.is_admin else "Regular",
        "tel": u.tel,
        "createTime": u.createTime,
    } for u in users]
    print_table(rows, USER_COLUMNS)


def print_records(title: str, records) -> None:
    print_section(f"{title} ({len(records)})")
    rows = [{
        "recordId": r.recordId,
        "bookId": r.bookId,
        "bookName": r.bookName,
        "borrowTime": r.borrowTime,
        "returnTime": r.returnTime,
        "dueDate": r.due_date,
        "status": r.status_label(),
    } for r in records]
    print_table(rows, RECORD_COLUMNS)


def print_book_details(book) -> None:
    print_section(f"Book details: {book.bookName}")
    fields = [
        ("Book ID", book.bookId),
        ("Title", book.bookName),
        ("Author", book.author),
        ("Category", book.category or "-"),
        ("Publisher", book.publisher or "-"),
        ("Published", book.publishTime or "-"),
        ("Stock (on shelf)", book.numStorage),
        ("Available to borrow", book.numCanBorrow),
        ("Reservations in queue", book.numBookinged),
    ]
    for label, value in fields:
        print(f"  {label:<24}: {value}")


def register_user_flow():
    """Interactive registration with the four PRD fields. Returns True on success."""
    print_section("New user registration")
    student_id = ask_valid("Student ID (letters and digits, max 20)", validator.validate_student_id)
    if student_id is None:
        return cancelled()
    name = ask_valid("Name (Chinese or English, max 20)", validator.validate_name)
    if name is None:
        return cancelled()
    password = ask_valid("Password (6-40 characters)", validator.validate_password, strip=False)
    if password is None:
        return cancelled()
    confirmation = ask_valid("Confirm password", validator.validate_password, strip=False)
    if confirmation is None:
        return cancelled()
    if password != confirmation:
        report(False, "The passwords do not match.")
        return False
    tel = ask_valid("Contact - phone or email (optional, press Enter to skip)", validator.validate_tel)
    if tel is None:
        return cancelled()
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    report(ok, message)
    return ok
