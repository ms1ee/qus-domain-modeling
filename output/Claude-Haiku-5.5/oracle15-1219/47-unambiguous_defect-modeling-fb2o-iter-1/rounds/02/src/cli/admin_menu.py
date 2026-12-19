"""Administrator main menu."""
from cli.book_menu import book_management_menu
from cli.circulation_menu import circulation_menu
from cli.console import LOGOUT, Menu
from cli.data_menu import backup_menu, data_menu
from cli.statistics_menu import statistics_menu
from cli.user_menu import user_menu
from cli.user_mgmt_menu import user_management_menu


def admin_menu():
    menu = Menu(
        "ADMINISTRATOR MENU",
        [
            ("u", "User management", user_management_menu),
            ("k", "Book management", book_management_menu),
            ("c", "Circulation management", circulation_menu),
            ("s", "System statistics", statistics_menu),
            ("d", "Data import / export", data_menu),
            ("p", "Backup and recovery", backup_menu),
            ("f", "Regular user functions", user_menu),
            ("l", "Logout", lambda: LOGOUT),
        ],
        help_topic="admin",
        back_label="Back (logs out)",
    )
    return menu.run()
