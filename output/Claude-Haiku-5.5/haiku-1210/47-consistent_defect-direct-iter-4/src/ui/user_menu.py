"""Regular-user functions: borrow, return, reserve and query.

These functions are shared with administrators, who can use them through
the administrator menu's "Regular user functions" entry.
"""
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from ui.console import (Menu, MenuItem, ask, ask_valid, print_section, print_table, print_title)
from utils.validators import validator

BOOK_TABLE_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
    ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]


def _result(ok, message):
    print(f"  {'[OK] ' if ok else '[!] '}{message}")


def _ask_book_id():
    return ask_valid("Book ID (empty to cancel)", validator.validate_book_id, allow_empty=True)


def borrow_for(student_id):
    print_title("Borrow a Book")
    book_id = _ask_book_id()
    if not book_id:
        print("  Cancelled.")
        return None
    ok, message = borrow_service.borrow_book(student_id, book_id)
    _result(ok, message)
    return None


def return_for(student_id):
    print_title("Return a Book")
    book_id = _ask_book_id()
    if not book_id:
        print("  Cancelled.")
        return None
    ok, message = borrow_service.return_book(student_id, book_id)
    _result(ok, message)
    return None


def reserve_for(student_id):
    print_title("Reserve a Book")
    print("  Reservations are available for books that are out of stock.")
    book_id = _ask_book_id()
    if not book_id:
        print("  Cancelled.")
        return None
    ok, message = borrow_service.reserve_book(student_id, book_id)
    _result(ok, message)
    return None


def cancel_reservation_for(student_id):
    print_title("Cancel a Reservation")
    book_id = _ask_book_id()
    if not book_id:
        print("  Cancelled.")
        return None
    ok, message = borrow_service.cancel_reservation(student_id, book_id)
    _result(ok, message)
    return None


def search_books_flow():
    print_title("Book Search (leave a field empty to skip it)")
    title = ask("Title keyword (fuzzy match): ")
    author = ask("Author (exact match): ")
    category = ask("Category (exact match): ")
    book_id = ask("Book ID (exact match): ")
    publisher = ask("Publisher (exact match): ")
    if not any([title, author, category, book_id, publisher]):
        print("  No conditions given: listing all books.")
    results = book_service.search_books(title=title or None, author=author or None,
                                        category=category or None, book_id=book_id or None,
                                        publisher=publisher or None)
    print(f"  {len(results)} book(s) found.")
    print_table(results, BOOK_TABLE_COLUMNS)
    return None


def book_status_flow():
    print_title("Book Status")
    book_id = _ask_book_id()
    if not book_id:
        print("  Cancelled.")
        return None
    status = borrow_service.get_book_status(book_id)
    if status is None:
        print("  [!] Book not found.")
        return None
    book = status["book"]
    print(f"  Title      : {book['BookName']}")
    print(f"  Book ID    : {book['BookId']}")
    print(f"  Author     : {book['Auth']}")
    print(f"  Category   : {book['Category'] or '-'}")
    print(f"  Publisher  : {book['Publisher'] or '-'}")
    print(f"  Published  : {book['PublishTime'] or '-'}")
    print(f"  Stock      : {book['NumStorage']} total, {book['NumCanBorrow']} available, "
          f"{book['NumStorage'] - book['NumCanBorrow']} on loan")
    print(f"  Reserved   : {book['NumBookinged']} waiting in queue")
    print_section("Current loans")
    print_table(status["loans"], [("StudentId", "Student ID"), ("Name", "Name"),
                                  ("BorrowTime", "Borrowed"), ("due_date", "Due date"),
                                  ("state", "Status")])
    print_section("Reservation queue")
    print_table(status["queue"], [("position", "Queue no."), ("StudentId", "Student ID"),
                                  ("Name", "Name")])
    return None


def history_for(student_id):
    print_title(f"Circulation History - {student_id}")
    history = borrow_service.get_user_history(student_id)
    current = history["current"]
    for row in current:
        row["state"] = "OVERDUE" if row["overdue"] else "On loan"
    print_section(f"Currently borrowed ({len(current)})")
    print_table(current, [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                          ("due_date", "Due date"), ("state", "Status")])
    print_section(f"Reservations ({len(history['reservations'])})")
    print_table(history["reservations"], [("BookId", "Book ID"), ("BookName", "Title"),
                                          ("BookingState", "Queue no.")])
    print_section(f"Past records ({len(history['past'])})")
    print_table(history["past"], [("BookId", "Book ID"), ("BookName", "Title"),
                                  ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])
    return None


def _session(action):
    """Wrap an action so it runs for the currently logged-in student."""
    def wrapper():
        student_id = auth_service.current_student_id()
        if student_id is None:
            print("  [!] Please log in first.")
            return None
        return action(student_id)
    return wrapper


def reservation_menu(student_id):
    Menu("Reservations", [
        MenuItem("1", "reserve", "Reserve an out-of-stock book", lambda: reserve_for(student_id)),
        MenuItem("2", "cancel", "Cancel one of my reservations", lambda: cancel_reservation_for(student_id)),
    ]).run()
    return None


def query_menu():
    Menu("Query", [
        MenuItem("1", "search", "Search books (multi-condition)", search_books_flow),
        MenuItem("2", "status", "Book status and circulation", book_status_flow),
        MenuItem("3", "history", "My circulation history", _session(history_for)),
    ]).run()
    return None


def build_user_functions_menu(back_label="Back"):
    return Menu("Regular User Functions", [
        MenuItem("1", "borrow", "Borrow a book", _session(borrow_for)),
        MenuItem("2", "return", "Return a book", _session(return_for)),
        MenuItem("3", "reserve", "Reservations", _session(reservation_menu)),
        MenuItem("4", "query", "Query books and my records", query_menu),
    ], back_label=back_label)


def logout_action():
    auth_service.logout()
    return True


def run_user_session():
    menu = build_user_functions_menu(back_label="Back (logs out)")
    menu.items.append(MenuItem("5", "logout", "Logout", logout_action))
    menu.run()
