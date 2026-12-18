"""Regular user menu. Administrators can open it as 'regular functions'."""
from services.auth_service import auth_service
from ui.circulation_ui import cancel_reservation_flow, borrow_flow, history_flow, reserve_flow, return_flow
from ui.console import Menu
from ui.query_ui import book_status_flow, search_books_flow


def _current_id():
    return auth_service.current_user.student_id


def build_user_menu(as_regular=True):
    user = auth_service.current_user
    label = f"{user.name} ({user.student_id})" if user else "-"
    menu = Menu(f"Regular User Menu - {label}")
    menu.add("1", "w", "Borrow book", lambda: borrow_flow(_current_id()))
    menu.add("2", "r", "Return book", lambda: return_flow(_current_id()))
    menu.add("3", "v", "Reserve book", lambda: reserve_flow(_current_id()))
    menu.add("4", "c", "Cancel reservation", lambda: cancel_reservation_flow(_current_id()))
    menu.add("5", "s", "Search books", search_books_flow)
    menu.add("6", "h", "My circulation history", lambda: history_flow(_current_id()))
    menu.add("7", "t", "Book status", book_status_flow)
    if as_regular:
        menu.add("0", "o", "Logout", lambda: "logout")
    else:
        menu.add_back(label="Back to administrator menu", shortcut="o")
    return menu
