"""Regular user menu (also available to administrators as personal functions)."""
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.book_service import book_service
from ui import forms
from ui.console import (
    MenuExit,
    confirm,
    print_error,
    print_header,
    print_info,
    print_success,
    print_table,
    run_menu,
)
from utils.validators import validator
from ui.console import ask_valid


def _allowed(permission: str) -> bool:
    if not auth_service.has_permission(permission):
        print_error("You do not have permission to perform this operation.")
        return False
    return True


def _my_id() -> str:
    return auth_service.current_user.student_id


def _report(ok: bool, message: str) -> None:
    (print_success if ok else print_error)(message)


def borrow_flow() -> None:
    if not _allowed("borrow"):
        return
    bid = forms.prompt_book_id()
    if bid is None:
        return
    _report(*borrow_service.borrow_book(_my_id(), bid))


def return_flow() -> None:
    if not _allowed("return"):
        return
    bid = forms.prompt_book_id()
    if bid is None:
        return
    _report(*borrow_service.return_book(_my_id(), bid))


def reserve_flow() -> None:
    if not _allowed("reserve"):
        return
    bid = forms.prompt_book_id()
    if bid is None:
        return
    _report(*borrow_service.reserve_book(_my_id(), bid))


def cancel_reservation_flow() -> None:
    if not _allowed("reserve"):
        return
    bid = forms.prompt_book_id()
    if bid is None:
        return
    if not confirm(f"Cancel your reservation for book '{bid}'?"):
        print_info("Cancelled.")
        return
    _report(*borrow_service.cancel_reservation(_my_id(), bid))


def records_flow() -> None:
    if not _allowed("query"):
        return
    records = borrow_service.list_user_records(_my_id())
    sections = [("Currently borrowed", "borrowed"), ("Reservations", "reserved"),
                ("Past records (returned)", "history")]
    for title, key in sections:
        print(f"\n--- {title} ---")
        print_table(records[key], forms.RECORD_COLUMNS)


def search_flow() -> None:
    if not _allowed("query"):
        return
    forms.search_books_interactive()


def status_flow() -> None:
    if not _allowed("query"):
        return
    bid = forms.prompt_book_id()
    if bid is None:
        return
    status = borrow_service.get_book_status(bid)
    if status is None:
        print_error("Book not found.")
        return
    forms.print_book_status(status)


def logout_flow() -> None:
    raise MenuExit()


def run_user_menu() -> None:
    """Show the regular user menu. Requires a logged-in user."""
    user = auth_service.current_user
    if user is None:
        print_error("Please log in first.")
        return
    run_menu(f"Regular User Menu - {user.name}", [
        ("w", "Borrow a book", borrow_flow),
        ("t", "Return a book", return_flow),
        ("v", "Reserve an out-of-stock book", reserve_flow),
        ("c", "Cancel a reservation", cancel_reservation_flow),
        ("r", "My circulation records", records_flow),
        ("s", "Search books", search_flow),
        ("d", "Book status and queue", status_flow),
        ("o", "Logout", logout_flow),
    ], back_label="Back (logs out)")
