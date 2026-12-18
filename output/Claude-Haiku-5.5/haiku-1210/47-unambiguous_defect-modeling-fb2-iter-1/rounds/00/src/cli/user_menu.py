"""Regular user menu (also available to administrators for their own account)."""
from cli.book_menu import book_status_flow, search_books_flow
from cli.circulation_menu import (
    borrow_flow,
    cancel_reservation_flow,
    my_records_flow,
    reserve_flow,
    return_flow,
)
from cli.menu import Menu
from services.auth_service import auth_service


def run_query_menu() -> None:
    user = auth_service.current_user
    Menu(
        "QUERY MENU",
        [
            ("1", "m", "My circulation records", lambda: my_records_flow(user.student_id)),
            ("2", "s", "Search books", search_books_flow),
            ("3", "v", "Book status", book_status_flow),
        ],
    ).run()


def run_user_menu() -> None:
    user = auth_service.current_user
    if user is None:
        print("  Please log in first.")
        return
    sid = user.student_id
    Menu(
        f"USER MENU - {user.name} ({sid})",
        [
            ("1", "b", "Borrow a book", lambda: borrow_flow(sid)),
            ("2", "r", "Return a book", lambda: return_flow(sid)),
            ("3", "v", "Reserve a book (join queue)", lambda: reserve_flow(sid)),
            ("4", "x", "Cancel a reservation", lambda: cancel_reservation_flow(sid)),
            ("5", "q", "Query (records, search, book status)", run_query_menu),
        ],
    ).run()
