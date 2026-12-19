"""User-level actions shared by the regular user menu and the administrator menu."""
from cli.io_utils import Menu, MenuItem, ask, print_table
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _current_student_id():
    user = auth_service.current_user
    if user is None:
        print("Please log in first.")
        return None
    return user.student_id


def _show_result(result):
    ok, message = result
    prefix = "[OK] " if ok else "[ERROR] "
    print(prefix + message)


def print_books(books):
    if not books:
        print("No books found.")
        return
    print_table(
        ["Book ID", "Title", "Author", "Category", "Publisher", "Published", "Stock", "Available", "Reserved"],
        [[b.book_id, b.book_name, b.auth, b.category or "-", b.publisher or "-",
          b.publish_time or "-", b.num_storage, b.num_can_borrow, b.num_booking] for b in books],
    )


def borrow_action():
    sid = _current_student_id()
    if sid is None:
        return
    book_id = ask("Enter book ID", validator.validate_book_id)
    _show_result(borrow_service.borrow_book(sid, book_id))


def return_action():
    sid = _current_student_id()
    if sid is None:
        return
    book_id = ask("Enter book ID to return", validator.validate_book_id)
    _show_result(borrow_service.return_book(sid, book_id))


def reserve_action():
    sid = _current_student_id()
    if sid is None:
        return
    book_id = ask("Enter book ID to reserve", validator.validate_book_id)
    _show_result(borrow_service.reserve_book(sid, book_id))


def cancel_reservation_action():
    sid = _current_student_id()
    if sid is None:
        return
    book_id = ask("Enter book ID of the reservation to cancel", validator.validate_book_id)
    _show_result(borrow_service.cancel_reservation(sid, book_id))


def history_action():
    sid = _current_student_id()
    if sid is None:
        return
    history = borrow_service.get_user_history(sid)
    if history is None:
        print("[ERROR] Could not load your history. Please try again later.")
        return
    print("\n--- Currently borrowed ---")
    print_table(["Book ID", "Title", "Borrowed", "Due", "Overdue"],
                [[h["BookId"], h["BookName"], h["BorrowTime"], h["due_date"],
                  "YES" if h["overdue"] else "no"] for h in history["current"]])
    print("\n--- Reservations ---")
    print_table(["Book ID", "Title", "Queue number"],
                [[h["BookId"], h["BookName"], h["BookingState"]] for h in history["reservations"]])
    print("\n--- Returned (past records) ---")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[h["BookId"], h["BookName"], h["BorrowTime"], h["ReturnTime"] or "-"]
                 for h in history["history"]])


def book_status_action():
    book_id = ask("Enter book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        print("Book not found.")
        return
    book = status["book"]
    print(f"\nTitle      : {book.book_name}")
    print(f"Book ID    : {book.book_id}")
    print(f"Author     : {book.auth}")
    print(f"Category   : {book.category or '-'}")
    print(f"Publisher  : {book.publisher or '-'}")
    print(f"Published  : {book.publish_time or '-'}")
    print(f"Stock      : {book.num_storage}")
    print(f"Available  : {status['available']}")
    print(f"On loan    : {status['on_loan']}")
    print(f"Reserved   : {status['reserved']}")
    if status["borrowers"]:
        print("Current borrowers:")
        print_table(["Student ID", "Name", "Borrowed"],
                    [[b["StudentId"], b["Name"], b["BorrowTime"]] for b in status["borrowers"]])


def _search_by_title():
    keyword = ask("Enter title keyword (partial match)", validator.validate_book_name)
    print_books(book_service.search_by_title(keyword))


def _search_by_author():
    author = ask("Enter author name (exact match)", validator.validate_author)
    print_books(book_service.search_by_author(author))


def _search_by_category():
    category = ask("Enter category", validator.validate_category)
    print_books(book_service.search_by_category(category))


def _search_by_book_id():
    book_id = ask("Enter book ID (exact match)", validator.validate_book_id)
    book = book_service.get_book_by_id(book_id)
    print_books([book] if book else [])


def _search_by_publisher():
    publisher = ask("Enter publisher (exact match)", validator.validate_publisher)
    print_books(book_service.search_by_publisher(publisher))


def search_menu():
    Menu(
        "Book Query",
        [
            MenuItem("1", "Search by title (fuzzy)", _search_by_title, "t"),
            MenuItem("2", "Search by author", _search_by_author, "a"),
            MenuItem("3", "Search by category", _search_by_category, "g"),
            MenuItem("4", "Search by book ID", _search_by_book_id, "d"),
            MenuItem("5", "Search by publisher", _search_by_publisher, "p"),
        ],
    ).run()
