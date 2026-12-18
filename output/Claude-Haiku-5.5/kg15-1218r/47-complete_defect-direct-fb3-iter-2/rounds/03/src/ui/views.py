"""Views and prompts shared by the main, user and administrator menus."""

from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from ui.console import (
    ask,
    ask_fields,
    ask_password,
    pause,
    print_error,
    print_result,
    print_section,
    print_table,
)
from utils.database import init_database  # noqa: F401  (ensures schema is ready for views)
from utils.logger import log_error
from utils.validators import validator

BOOK_COLUMNS = [
    ("book_id", "Book ID", 14),
    ("book_name", "Title", 26),
    ("auth", "Author", 12),
    ("category", "Category", 10),
    ("publisher", "Publisher", 14),
    ("available", "Avail.", 6),
    ("stock", "Stock", 6),
]

HISTORY_COLUMNS = [
    ("book_id", "Book ID", 14),
    ("title", "Title", 24),
    ("borrow_date", "Borrowed", 11),
    ("due_date", "Due", 11),
    ("return_date", "Returned", 11),
    ("status", "Status", 22),
]

LOAN_COLUMNS = [
    ("student_id", "Student ID", 12),
    ("name", "Name", 10),
    ("book_id", "Book ID", 12),
    ("title", "Title", 22),
    ("borrow_date", "Borrowed", 11),
    ("due_date", "Due", 11),
    ("status", "Status", 18),
]

QUEUE_COLUMNS = [
    ("queue_position", "Queue #", 8),
    ("student_id", "Student ID", 12),
    ("name", "Name", 10),
    ("book_id", "Book ID", 12),
    ("title", "Title", 26),
    ("borrow_date", "Requested", 11),
]


# ----------------------------------------------------------------------
# Permission helpers
# ----------------------------------------------------------------------
def require_login():
    if not auth_service.is_logged_in():
        print_error("You must be logged in to do this.")
        return False
    return True


def require_admin():
    if not auth_service.is_admin():
        print_error("Access denied: administrator privileges are required.")
        return False
    return True


def current_student_id():
    return auth_service.current_student_id()


# ----------------------------------------------------------------------
# Book views
# ----------------------------------------------------------------------
def book_row(book):
    return {
        "book_id": book.book_id,
        "book_name": book.book_name,
        "auth": book.auth,
        "category": book.category or "-",
        "publisher": book.publisher or "-",
        "available": book.num_can_borrow,
        "stock": book.num_storage,
    }


def show_books(books):
    print_table([book_row(book) for book in books], BOOK_COLUMNS)
    print(f"  Total: {len(books)} book(s)")


def print_book_detail(book):
    print_section(f"Book details: {book.book_name}")
    rows = [
        ("Book ID", book.book_id),
        ("Title", book.book_name),
        ("Author", book.auth),
        ("Category", book.category or "-"),
        ("Publisher", book.publisher or "-"),
        ("Publication date", book.publish_time or "-"),
        ("Stock quantity", book.num_storage),
        ("Available to borrow", book.num_can_borrow),
        ("Reservations (queue)", book.num_booked),
        ("Status", book.status),
    ]
    for label, value in rows:
        print(f"  {label:<22}: {value}")


def _keyword_check(text):
    if len(text) > 30:
        return False, "Keyword is too long (max 30 characters)."
    if any(ord(ch) < 32 for ch in text):
        return False, "Keyword contains illegal characters."
    return True, ""


def search_books_flow():
    print_section("Search books")
    print("  [1] Title (fuzzy match)   [2] Author (exact)   [3] Category (exact)")
    print("  [4] Book ID (exact)       [5] Publisher (exact)")
    choice = input("Choose search type (1-5): ").strip()
    fields = {"1": "title", "2": "author", "3": "category", "4": "book_id", "5": "publisher"}
    if choice not in fields:
        print_error("Invalid search type.")
        return
    keyword = ask("Enter keyword", check=_keyword_check)
    if keyword is None:
        print("Search cancelled.")
        return
    books = book_service.search_books(**{fields[choice]: keyword})
    print_result(True, f"{len(books)} book(s) found.")
    show_books(books)
    pause()


def book_status_flow():
    print_section("Book status query")
    book_id = ask("Book ID", check=validator.validate_book_id)
    if book_id is None:
        print("Query cancelled.")
        return
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print_error(f"Book '{book_id}' was not found.")
        return
    print_book_detail(status["book"])
    print_section("Current loans")
    print_table(status["loans"], LOAN_COLUMNS)
    print_section("Reservation queue")
    print_table(status["reservations"], QUEUE_COLUMNS)
    pause()


# ----------------------------------------------------------------------
# Personal history
# ----------------------------------------------------------------------
def history_flow():
    if not require_login():
        return
    history = borrow_service.get_user_history(current_student_id())
    if history is None:
        print_error("Your circulation history could not be loaded. Please try again later.")
        return
    print_section(f"Currently borrowed ({len(history['current'])})")
    print_table(history["current"], HISTORY_COLUMNS)
    print_section(f"Active reservations ({len(history['reservations'])})")
    print_table(history["reservations"], HISTORY_COLUMNS)
    print_section(f"Past records - returned ({len(history['history'])})")
    print_table(history["history"], HISTORY_COLUMNS)
    pause()


# ----------------------------------------------------------------------
# Registration (used by guests and administrators)
# ----------------------------------------------------------------------
def register_flow():
    print_section("User registration")
    data = ask_fields([
        ("student_id", "Student ID (letters and digits)", validator.validate_student_id, True),
        ("name", "Name (1-20 characters)", validator.validate_name, True),
    ])
    if data is None:
        print("Registration cancelled.")
        return
    password = ask_password("Password")
    ok, err = validator.validate_password(password)
    if not ok:
        print_error(err)
        return
    confirm_password = ask_password("Confirm password")
    if password != confirm_password:
        print_error("The passwords do not match.")
        return
    contact = ask("Contact phone/email (optional)", check=validator.validate_tel, required=False)
    if contact is None:
        print("Registration cancelled.")
        return
    try:
        ok, message = user_service.register_user(
            data["student_id"], data["name"], password, contact or None
        )
    except Exception as exc:  # defensive: never crash the menu
        log_error("register_flow", repr(exc))
        ok, message = False, "Registration failed due to an unexpected error."
    print_result(ok, message)
