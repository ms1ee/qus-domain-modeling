"""Regular user menu: borrow, return, reserve and query functions (also used by administrators)."""
from cli.console import (
    BOOK_COLUMNS,
    HISTORY_COLUMNS,
    LOAN_COLUMNS,
    QUEUE_COLUMNS,
    MenuItem,
    pause,
    print_rows,
    prompt,
    run_menu,
    to_rows,
)
from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _current_student_id():
    return auth_service.current_student_id()


def _resolve_student(student_id):
    sid = student_id or _current_student_id()
    if not sid:
        print("  Please log in first.")
    return sid


def borrow_flow(student_id=None):
    sid = _resolve_student(student_id)
    if not sid:
        return None
    print(f"\n--- Borrow a book (student {sid}, limit {MAX_BORROW_LIMIT} books, "
          f"{LOAN_PERIOD_DAYS}-day loan) ---")
    book_id = prompt("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(sid, book_id)
    print(f"  {message}")
    pause()
    return None


def return_flow(student_id=None):
    sid = _resolve_student(student_id)
    if not sid:
        return None
    print(f"\n--- Return a book (student {sid}) ---")
    book_id = prompt("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, book_id)
    print(f"  {message}")
    pause()
    return None


def reserve_flow(student_id=None):
    sid = _resolve_student(student_id)
    if not sid:
        return None
    print(f"\n--- Reserve a book (student {sid}) ---")
    book_id = prompt("Book ID", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(sid, book_id)
    print(f"  {message}")
    pause()
    return None


def cancel_reservation_flow(student_id=None):
    sid = _resolve_student(student_id)
    if not sid:
        return None
    book_id = prompt("Book ID of the reservation to cancel", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(sid, book_id)
    print(f"  {message}")
    pause()
    return None


def reservation_menu(student_id=None):
    items = [
        MenuItem("1", "r", "Reserve a book", lambda: reserve_flow(student_id)),
        MenuItem("2", "c", "Cancel a reservation", lambda: cancel_reservation_flow(student_id)),
    ]
    return run_menu("RESERVATION MENU", items, back_label="Back")


def search_books_flow():
    print("\n--- Search books (fill in at least one criterion; press Enter to skip) ---")
    title = prompt("Title keyword (partial match)", validator.validate_keyword, allow_empty=True)
    author = prompt("Author (exact match)", validator.validate_author, allow_empty=True)
    category = prompt("Category (exact match)", validator.validate_category, allow_empty=True)
    publisher = prompt("Publisher (exact match)", validator.validate_publisher, allow_empty=True)
    book_id = prompt("Book ID (exact match)", validator.validate_book_id, allow_empty=True)
    if not any([title, author, category, publisher, book_id]):
        print("  Please enter at least one search criterion.")
        pause()
        return None
    books = book_service.search_books(title=title, author=author, category=category,
                                      publisher=publisher, book_id=book_id)
    print(f"\n  {len(books)} book(s) found:")
    print_rows(to_rows(books), BOOK_COLUMNS)
    pause()
    return None


def book_status_flow(show_borrowers=None):
    if show_borrowers is None:
        show_borrowers = auth_service.is_admin()
    sid = _current_student_id()
    book_id = prompt("Book ID", validator.validate_book_id)
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print("  Book not found.")
        pause()
        return None
    book = status["book"]
    print(f"\n  Title          : {book.bookName}")
    print(f"  Book ID        : {book.bookId}")
    print(f"  Author         : {book.author}")
    print(f"  Category       : {book.category or '-'}")
    print(f"  Publisher      : {book.publisher or '-'}")
    print(f"  Publish date   : {book.publishTime or '-'}")
    print(f"  Stock          : {book.numStorage}")
    print(f"  Available      : {book.numCanBorrow}")
    print(f"  Reserved       : {book.numBookinged}")
    loans = status["loans"]
    queue = status["queue"]
    if show_borrowers:
        print("\n  Current loans:")
        print_rows(loans, LOAN_COLUMNS)
        print("\n  Reservation queue:")
        print_rows(queue, QUEUE_COLUMNS)
    else:
        print(f"  Copies on loan : {len(loans)}")
        mine = [row for row in queue if row["StudentId"] == sid]
        if mine:
            print(f"  Your queue position: {mine[0]['BookingState']}")
        else:
            print(f"  Reservations queued: {len(queue)}")
    pause()
    return None


def history_flow(student_id=None):
    sid = _resolve_student(student_id)
    if not sid:
        return None
    data = borrow_service.get_user_circulation(sid)
    print(f"\n  Student {sid} - active loans: {len(data['borrowed'])} / {MAX_BORROW_LIMIT}")
    print("\n  [Currently borrowed]")
    print_rows(data["borrowed"], HISTORY_COLUMNS)
    print("\n  [Reservations]")
    print_rows(data["reserved"], HISTORY_COLUMNS)
    print("\n  [Borrowing history - returned]")
    print_rows(data["history"], HISTORY_COLUMNS)
    pause()
    return None


def query_menu(student_id=None):
    items = [
        MenuItem("1", "s", "Search books", search_books_flow),
        MenuItem("2", "k", "Book status", book_status_flow),
        MenuItem("3", "m", "My circulation history", lambda: history_flow(student_id)),
    ]
    return run_menu("QUERY MENU", items, back_label="Back")


def user_menu():
    """Regular user main menu (requires a logged-in session)."""
    if not auth_service.is_logged_in():
        print("  Please log in first.")
        return None
    user = auth_service.current_user
    items = [
        MenuItem("1", "b", "Borrow a book", borrow_flow),
        MenuItem("2", "r", "Return a book", return_flow),
        MenuItem("3", "v", "Reservation queue", reservation_menu),
        MenuItem("4", "f", "Query & circulation history", query_menu),
    ]
    return run_menu(f"REGULAR USER MENU - {user.name} ({user.studentId})", items, back_label="Back")
