"""Administrator main menu."""
from cli.book_menu import run_book_management
from cli.circulation_menu import run_circulation_management
from cli.console import Menu, MenuItem, require_admin
from cli.data_menu import run_data_menu
from cli.stats_menu import run_stats_menu
from cli.user_admin_menu import run_user_admin_menu
from cli.user_menu import run_user_menu
from services.auth_service import auth_service


def run_admin_menu():
    if not require_admin():
        return
    name = auth_service.current_user.get("Name", "")
    Menu(
        f"ADMINISTRATOR MENU - {name}",
        [
            MenuItem("1", "u", "User management", run_user_admin_menu),
            MenuItem("2", "k", "Book management", run_book_management),
            MenuItem("3", "c", "Circulation management", run_circulation_management),
            MenuItem("4", "s", "System statistics", run_stats_menu),
            MenuItem("5", "d", "Data import/export and backup", run_data_menu),
            MenuItem("6", "f", "Regular user functions",
                     lambda: run_user_menu(back_label="Back to administrator menu")),
        ],
        back_label="Logout",
    ).run()
