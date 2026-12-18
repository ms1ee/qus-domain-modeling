"""Regular user menu: borrow, return, reserve and query."""
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from ui.book_views import book_status_flow, search_books_menu
from ui.console import ask, pause, print_header, print_table, run_menu
from utils.validators import validator


def _student_id():
    user = auth_service.current_user
    if user is None:
        print("Please log in first.")
        pause()
        return None
    return user.student_id


def borrow_flow():
    sid = _student_id()
    if sid is None:
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(sid, book_id)
    print(f"  {message}")
    pause()


def return_flow():
    sid = _student_id()
    if sid is None:
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(sid, book_id)
    print(f"  {message}")
    pause()


def reserve_flow():
    sid = _student_id()
    if sid is None:
        return
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.reserve_book(sid, book_id)
    print(f"  {message}")
    pause()


def show_records():
    sid = _student_id()
    if sid is None:
        return
    data = borrow_service.get_user_circulation(sid)
    if data is None:
        print("  Records could not be loaded. See the system log for details.")
        pause()
        return
    print_header("CURRENT BORROWS")
    print_table(
        ["Book ID", "Title", "Borrowed", "Due", "Status"],
        [[b["book_id"], b["book_name"], b["borrow_time"], b["due_date"],
          "OVERDUE" if b["overdue"] else "On time"] for b in data["borrowed"]],
    )
    print_header("RESERVATIONS")
    print_table(
        ["Book ID", "Title", "Queue number"],
        [[r["book_id"], r["book_name"], r["queue_number"]] for r in data["reserved"]],
    )
    print_header("HISTORY (RETURNED)")
    print_table(
        ["Book ID", "Title", "Borrowed", "Returned"],
        [[h["book_id"], h["book_name"], h["borrow_time"], h["return_time"]] for h in data["history"]],
    )
    pause()


def query_menu():
    run_menu("QUERY", [
        ("m", "My circulation records", show_records),
        ("s", "Search books", search_books_menu),
        ("t", "Book status", book_status_flow),
    ], back_label="Back")


def user_menu():
    user = auth_service.current_user
    if user is None:
        print("Please log in first.")
        pause()
        return
    run_menu(f"USER MENU - {user.name} ({user.student_id})", [
        ("o", "Borrow a book", borrow_flow),
        ("i", "Return a book", return_flow),
        ("r", "Reserve a book", reserve_flow),
        ("q", "Query records and books", query_menu),
    ], back_label="Log out")
