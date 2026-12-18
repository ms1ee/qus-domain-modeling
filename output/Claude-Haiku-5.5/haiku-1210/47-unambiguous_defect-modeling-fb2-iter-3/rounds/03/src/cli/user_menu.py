"""Regular user (reader) menu."""
from cli.common_actions import (
    action_book_details,
    action_borrow,
    action_change_password,
    action_history,
    action_reserve,
    action_return,
    action_search,
)
from cli.console import print_error, pause
from cli.help_menu import show_help
from cli.menu import BACK, Menu, MenuItem
from services.auth_service import auth_service


def run_user_menu():
    """Show the reader menu for the logged-in user. Returns BACK or EXIT."""
    user = auth_service.current_user
    if user is None:
        print_error("Please log in first.")
        pause()
        return BACK
    menu = Menu(
        f"Reader Menu - {user.name} ({user.studentId})",
        [
            MenuItem("1", "Borrow a book", lambda: action_borrow(user.studentId), "o"),
            MenuItem("2", "Return a book", lambda: action_return(user.studentId), "e"),
            MenuItem("3", "Reserve a book", lambda: action_reserve(user.studentId), "v"),
            MenuItem("4", "Search books", action_search, "s"),
            MenuItem("5", "View book details and circulation status", action_book_details, "d"),
            MenuItem("6", "My circulation history", lambda: action_history(user.studentId), "h"),
            MenuItem("7", "Change my password", lambda: action_change_password(user.studentId), "p"),
            MenuItem("0", "Logout", lambda: BACK, "b"),
        ],
        help_callback=show_help,
    )
    return menu.run()
