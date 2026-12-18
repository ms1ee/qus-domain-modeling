"""Helpers shared by the user and administrator menus."""
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.console import ask, print_error, print_info, print_section, print_table
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Pub. date"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]


def require_login():
    if not auth_service.is_logged_in():
        print_error("You must log in first.")
        return False
    return True


def require_admin():
    if not auth_service.is_admin():
        print_error("Administrator privileges are required for this function.")
        return False
    return True


def guard(handler, admin=False):
    """Wrap a menu handler so the permission is verified before every call."""
    def wrapper():
        if not require_login():
            return
        if admin and not require_admin():
            return
        handler()
    return wrapper


def current_student_id():
    return auth_service.current_user["StudentId"]


def prompt_student_id(label="Student ID"):
    return ask(f"{label}: ", check=validator.validate_student_id)


def prompt_book_id(label="Book ID"):
    return ask(f"{label}: ", check=validator.validate_book_id)


def print_books(rows):
    print_table(rows, BOOK_COLUMNS)


def search_books_interactive():
    """Multi-condition book search. Empty fields are skipped."""
    print_section("Search books (press Enter to skip a field)")
    title = ask("Title keyword (partial match): ", check=validator.validate_book_name, allow_empty=True)
    author = ask("Author (exact): ", check=validator.validate_author, allow_empty=True)
    category = ask("Category (exact): ", check=validator.validate_category, allow_empty=True)
    publisher = ask("Publisher (exact): ", check=validator.validate_publisher, allow_empty=True)
    book_id = ask("Book ID (exact): ", check=validator.validate_book_id, allow_empty=True)
    criteria = [title, author, category, publisher, book_id]
    if not any(criteria):
        print_info("No conditions given: listing all books.")
    rows = book_service.search_books(
        title=title or None,
        author=author or None,
        category=category or None,
        publisher=publisher or None,
        book_id=book_id or None,
    )
    print_books(rows)
    return rows


def show_book_details(book_id):
    status = book_service.get_book_status(book_id)
    if status is None:
        print_error("Book not found.")
        return
    book = status["book"]
    print_section(f"Book details: {book['BookId']}")
    fields = [
        ("Title", "BookName"), ("Book ID", "BookId"), ("Author", "Auth"),
        ("Category", "Category"), ("Publisher", "Publisher"),
        ("Publication date", "PublishTime"), ("Total stock", "NumStorage"),
        ("Available now", "NumCanBorrow"), ("Reservations", "NumBookinged"),
    ]
    for label, key in fields:
        value = book[key]
        shown = "-" if value in (None, "") else value
        print(f"  {label:<17}: {shown}")
    print_section(f"Circulation status: {len(status['loans'])} on loan")
    if status["loans"]:
        print_table(status["loans"], [("StudentId", "Student ID"), ("Name", "Name"),
                                      ("BorrowTime", "Borrowed"), ("due_date", "Due date"),
                                      ("overdue", "Overdue")])
    else:
        print_info("No copies are currently on loan.")
    print_section(f"Reservation queue: {len(status['reservations'])}")
    if status["reservations"]:
        print_table(status["reservations"], [("QueueNo", "Queue No."), ("StudentId", "Student ID"),
                                             ("Name", "Name")])
    else:
        print_info("No reservations are pending.")


def show_loans(rows):
    print_table(rows, [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                       ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("due_date", "Due date"),
                       ("overdue", "Overdue")])


__all__ = ["borrow_service"]
