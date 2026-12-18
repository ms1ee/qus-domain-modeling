"""Administrator main menu (level 2). Access is checked before opening."""
from cli.console import report
from cli.management_menus import (
    run_book_management,
    run_circulation,
    run_data,
    run_statistics,
    run_user_management,
)
from cli.menu import Menu
from cli.user_menu import UserMenu
from services.auth_service import auth_service


class AdminMenu:
    def __init__(self):
        self.menu = Menu("ADMINISTRATOR MENU", [
            ("u", "User management", run_user_management),
            ("k", "Book management", run_book_management),
            ("c", "Circulation management", run_circulation),
            ("s", "System statistics", run_statistics),
            ("d", "Data import/export & backup", run_data),
            ("r", "Regular user functions", lambda: UserMenu().run()),
        ])

    def run(self):
        if not auth_service.is_admin():
            report(False, "Access denied: administrator privileges are required.")
            return
        self.menu.run()
