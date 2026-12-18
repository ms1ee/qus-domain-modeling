"""Regular user functions: borrow, return, reserve, search, history, status and registration."""
from cli.console import (
    ask, ask_valid, print_header, print_table, press_enter, run_menu, show_result,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID", 14),
    ("BookName", "Title", 24),
    ("Auth", "Author", 14),
    ("Category", "Category", 10),
    ("Publisher", "Publisher", 16),
    ("NumCanBorrow", "Available", 9),
    ("NumBookinged", "Reserved", 8),
]


def _target_student_id():
    """Regular users act only for themselves; administrators may act for any student."""
    own = auth_service.current_user["StudentId"]
    if not auth_service.is_admin():
        return own
    value = ask_valid(f"Student ID of the borrower [Enter = {own}]", validator.validate_student_id, optional=True)
    if value is None:
        return None
    return value or own


def borrow_flow():
    print_header("BORROW A BOOK")
    student_id = _target_student_id()
    if student_id is None:
        return
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(student_id, book_id)
    show_result(ok, message)


def return_flow():
    print_header("RETURN A BOOK")
    student_id = _target_student_id()
    if student_id is None:
        return
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(student_id, book_id)
    show_result(ok, message)


def reserve_flow():
    print_header("RESERVE A BOOK")
    print("  Reservations are only accepted when the book is out of stock.")
    student_id = _target_student_id()
    if student_id is None:
        return
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.reserve_book(student_id, book_id)
    show_result(ok, message)


def search_flow():
    print_header("SEARCH BOOKS")
    print("  Leave a field empty to skip it. At least one condition is required.")
    title = ask("Title keyword (fuzzy match): ")
    author = ask("Author (exact match): ")
    category = ask("Category (exact match): ")
    publisher = ask("Publisher (exact match): ")
    book_id = ask("Book ID (exact match): ")
    if not any([title, author, category, publisher, book_id]):
        show_result(False, "Please enter at least one search condition.")
        return
    results = book_service.search_books(
        title=title or None,
        author=author or None,
        category=category or None,
        book_id=book_id or None,
        publisher=publisher or None,
    )
    print(f"  Found {len(results)} book(s).")
    print_table(results, BOOK_COLUMNS)
    press_enter()


def history_flow():
    print_header("MY CIRCULATION HISTORY")
    student_id = _target_student_id()
    if student_id is None:
        return
    data = borrow_service.get_user_history(student_id)
    if data is None:
        show_result(False, "Could not load the circulation history.")
        return
    print("  Currently borrowed:")
    print_table(data["borrowing"], [
        ("BookId", "Book ID", 14), ("BookName", "Title", 24), ("BorrowTime", "Borrowed", 11),
        ("DueDate", "Due", 11), ("Status", "Status", 9),
    ])
    print("\n  Returned (past records):")
    print_table(data["returned"], [
        ("BookId", "Book ID", 14), ("BookName", "Title", 24),
        ("BorrowTime", "Borrowed", 11), ("ReturnTime", "Returned", 11),
    ])
    print("\n  Reservations (queue):")
    print_table(data["reservations"], [
        ("QueueNumber", "Queue", 6), ("BookId", "Book ID", 14), ("BookName", "Title", 24),
    ])
    press_enter()


def status_flow():
    print_header("BOOK STATUS")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        show_result(False, "Book not found.")
        return
    book = status["book"]
    print(f"  Title        : {book['BookName']}")
    print(f"  Book ID      : {book['BookId']}")
    print(f"  Author       : {book['Auth']}")
    print(f"  Category     : {book.get('Category') or '-'}")
    print(f"  Publisher    : {book.get('Publisher') or '-'}")
    print(f"  Publish date : {book.get('PublishTime') or '-'}")
    print(f"  Total copies : {status['total_copies']}")
    print(f"  Stock        : {book['NumStorage']}")
    print(f"  Available    : {book['NumCanBorrow']}")
    print(f"  Reserved     : {book['NumBookinged']}")
    print("\n  Active loans:")
    print_table(status["loans"], [("StudentId", "Student ID", 12), ("Name", "Name", 16),
                                  ("BorrowTime", "Borrowed", 11)])
    print("\n  Reservation queue:")
    print_table(status["reservations"], [("QueueNumber", "Queue", 6), ("StudentId", "Student ID", 12),
                                         ("Name", "Name", 16)])
    press_enter()


def register_flow():
    print_header("USER REGISTRATION")
    student_id = ask_valid("Student ID (4-10 letters/digits)", validator.validate_student_id)
    if student_id is None:
        return
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        return
    password = ask_valid("Password (6-20 characters, no spaces)", validator.validate_password)
    if password is None:
        return
    confirmation = ask("Confirm password: ")
    if confirmation != password:
        show_result(False, "Passwords do not match.")
        return
    tel = ask_valid("Contact (phone or e-mail)", validator.validate_tel, optional=True)
    if tel is None:
        return
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    show_result(ok, message)


def run_user_menu():
    name = auth_service.current_user.get("Name", "")
    run_menu(f"STUDENT MENU - {name}", [
        ("1", "l", "Borrow a book", borrow_flow),
        ("2", "r", "Return a book", return_flow),
        ("3", "v", "Reserve an out-of-stock book", reserve_flow),
        ("4", "s", "Search books", search_flow),
        ("5", "i", "My circulation history", history_flow),
        ("6", "t", "Book status", status_flow),
    ], exit_label="Logout")
