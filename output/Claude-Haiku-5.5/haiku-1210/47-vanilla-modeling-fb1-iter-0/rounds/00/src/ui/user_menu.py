"""Regular user menus and shared book query prompts."""
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.console import ask, ask_validated, print_header, print_table, run_menu, show_result
from ui.help_text import show_help
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"),
    ("BookName", "Title"),
    ("Auth", "Author"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("PublishTime", "Publish date"),
    ("NumStorage", "Stock"),
    ("NumCanBorrow", "Available"),
    ("NumBookinged", "Reserved"),
]


def ask_book_id():
    return ask_validated("Book ID", validator.validate_book_id)


def _student_id() -> str:
    return auth_service.current_user.student_id


def _borrow():
    book_id = ask_book_id()
    if book_id is None:
        return
    ok, msg = borrow_service.borrow_book(_student_id(), book_id)
    show_result(ok, msg)


def _return():
    book_id = ask_book_id()
    if book_id is None:
        return
    ok, msg = borrow_service.return_book(_student_id(), book_id)
    show_result(ok, msg)


def _reserve():
    book_id = ask_book_id()
    if book_id is None:
        return
    ok, msg = borrow_service.reserve_book(_student_id(), book_id)
    show_result(ok, msg)


def _cancel_reservation():
    book_id = ask_book_id()
    if book_id is None:
        return
    ok, msg = borrow_service.cancel_reservation(_student_id(), book_id)
    show_result(ok, msg)


def _my_records():
    records = borrow_service.get_user_records(_student_id())
    if records is None:
        print("  [ERROR] Could not load your records. Please try again later.")
        return
    print_header("Currently borrowed")
    print_table(
        [r.to_row() for r in records["borrowed"]],
        [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed on"),
         ("DueDate", "Due date"), ("Status", "Status")],
    )
    print_header("Reservations")
    print_table(
        [r.to_row() for r in records["reserved"]],
        [("BookId", "Book ID"), ("BookName", "Title"), ("QueueNo", "Queue no."), ("BorrowTime", "Requested on")],
    )
    print_header("History (returned)")
    print_table(
        [r.to_row() for r in records["history"]],
        [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed on"), ("ReturnTime", "Returned at")],
    )


def search_books_prompt():
    print("Leave a field empty to skip it. At least one condition is required.")
    title = ask("Title keyword (fuzzy match): ")
    author = ask("Author (exact match): ")
    category = ask("Category (exact match): ")
    publisher = ask("Publisher (exact match): ")
    book_id = ask("Book ID (exact match): ")
    if not any([title, author, category, publisher, book_id]):
        print("  [ERROR] Please enter at least one search condition.")
        return
    if len(title) > 30 or len(author) > 20 or len(category) > 10 or len(publisher) > 30:
        print("  [ERROR] A search keyword is too long.")
        return
    if book_id:
        ok, err = validator.validate_book_id(book_id)
        if not ok:
            print(f"  [ERROR] {err}")
            return
    books = book_service.search_books(title=title, author=author, category=category,
                                      book_id=book_id, publisher=publisher)
    print(f"  Found {len(books)} book(s).")
    print_table([b.to_row() for b in books], BOOK_COLUMNS)


def show_book_status():
    book_id = ask_book_id()
    if book_id is None:
        return
    status = book_service.get_book_status(book_id)
    if status is None:
        print("  [ERROR] Book not found.")
        return
    book = status["book"]
    print_header(f"Book status: {book.book_name}")
    details = [
        ("Book ID", book.book_id), ("Author", book.author), ("Category", book.category or "-"),
        ("Publisher", book.publisher or "-"), ("Publish date", book.publish_time or "-"),
        ("Total stock", book.num_storage), ("Available", book.num_can_borrow),
        ("Reservations", book.num_booked),
    ]
    for label, value in details:
        print(f"  {label:<14}: {value}")
    print("\n  Current borrowers:")
    print_table(status["borrowers"], [("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed on")])
    print("\n  Reservation queue:")
    print_table(
        status["reservations"],
        [("QueueNo", "Queue no."), ("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Requested on")],
    )


def _change_password():
    old = ask("Current password: ")
    new = ask_validated("New password (6-32 characters)", validator.validate_password)
    if new is None:
        return
    if ask("Confirm new password: ") != new:
        print("  [ERROR] Passwords do not match.")
        return
    ok, msg = auth_service.change_password(old, new)
    show_result(ok, msg)


def run_user_menu(as_admin_context: bool = False) -> None:
    """Regular user menu. Administrators reach it via the admin menu (as_admin_context=True)."""
    if not auth_service.is_logged_in():
        print("  [ERROR] Please log in first.")
        return
    options = [
        ("1", "b", "Borrow a book", _borrow),
        ("2", "t", "Return a book", _return),
        ("3", "v", "Reserve a book (joins queue when out of stock)", _reserve),
        ("4", "c", "Cancel a reservation", _cancel_reservation),
        ("5", "m", "My borrowing records", _my_records),
        ("6", "s", "Search books", search_books_prompt),
        ("7", "d", "Book status and circulation", show_book_status),
        ("8", "p", "Change password", _change_password),
        ("9", "h", "Help", show_help),
    ]
    run_menu(f"User Menu - {auth_service.current_user.name}", options,
             exit_label="Back" if as_admin_context else "Logout")
    if not as_admin_context:
        auth_service.logout()
