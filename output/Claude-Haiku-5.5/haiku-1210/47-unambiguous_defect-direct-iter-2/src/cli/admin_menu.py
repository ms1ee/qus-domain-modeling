"""Administrator main menu."""
from cli.admin_books import build_book_admin_menu
from cli.admin_circulation import build_circulation_menu
from cli.admin_system import build_backup_menu, build_data_menu, build_system_menu
from cli.admin_users import build_user_admin_menu
from cli.console import Menu
from cli.user_menu import build_user_menu


def build_admin_menu():
    return Menu(
        "ADMINISTRATOR MENU",
        [
            ("1", "u", "User management", lambda: build_user_admin_menu().run()),
            ("2", "k", "Book management", lambda: build_book_admin_menu().run()),
            ("3", "c", "Circulation management", lambda: build_circulation_menu().run()),
            ("4", "i", "System statistics and charts", lambda: build_system_menu().run()),
            ("5", "d", "Data import / export", lambda: build_data_menu().run()),
            ("6", "y", "Backup and recovery", lambda: build_backup_menu().run()),
            ("7", "m", "Regular user functions", lambda: build_user_menu().run()),
        ],
        back_text="Logout",
        role="admin",
    )
