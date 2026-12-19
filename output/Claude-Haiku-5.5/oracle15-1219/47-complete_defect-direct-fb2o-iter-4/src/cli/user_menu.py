"""Regular user menu: borrow, return, reserve, query and personal history."""
from cli.actions import (
    book_status_action,
    borrow_action,
    cancel_reservation_action,
    history_action,
    return_action,
    reserve_action,
    search_menu,
)
from cli.io_utils import Menu, MenuItem
from services.auth_service import auth_service


class UserMenu:
    def run(self):
        user = auth_service.current_user
        if user is None:
            print("Please log in first.")
            return
        Menu(
            f"User Menu - {user.name} ({user.student_id})",
            [
                MenuItem("1", "Borrow a book", borrow_action, "o"),
                MenuItem("2", "Return a book", return_action, "r"),
                MenuItem("3", "Reserve an out-of-stock book", reserve_action, "v"),
                MenuItem("4", "Cancel a reservation", cancel_reservation_action, "n"),
                MenuItem("5", "Query books", search_menu, "f"),
                MenuItem("6", "My circulation history", history_action, "i"),
                MenuItem("7", "Book status", book_status_action, "s"),
            ],
            allow_back=True,
            back_label="Logout (back to main menu)",
        ).run()
