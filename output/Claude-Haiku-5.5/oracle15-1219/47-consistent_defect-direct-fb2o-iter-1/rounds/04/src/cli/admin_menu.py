"""Administrator main menu."""
from cli.book_menu import BookManagementMenu
from cli.circulation_menu import CirculationMenu, StatsMenu
from cli.data_menu import DataMenu
from cli.menu_utils import Menu, MenuItem, print_result
from cli.user_management_menu import UserManagementMenu
from cli.user_menu import UserMenu
from services.auth_service import auth_service


class AdminMenu:
    def __init__(self):
        self.menu = Menu("ADMINISTRATOR MENU", [
            MenuItem("1", "u", "User management", self._run(UserManagementMenu)),
            MenuItem("2", "b", "Book management", self._run(BookManagementMenu)),
            MenuItem("3", "c", "Circulation management", self._run(CirculationMenu)),
            MenuItem("4", "s", "System statistics", self._run(StatsMenu)),
            MenuItem("5", "d", "Data import/export and backup", self._run(DataMenu)),
            MenuItem("6", "r", "Regular user functions", self._regular_functions),
            MenuItem("0", "q", "Logout (back to main menu)", None, back=True),
        ])

    @staticmethod
    def _run(menu_class):
        def action():
            if not auth_service.is_admin():
                print_result(False, "Access denied: administrator privileges required.")
                return
            menu_class().run()
        return action

    @staticmethod
    def _regular_functions():
        if not auth_service.is_admin():
            print_result(False, "Access denied: administrator privileges required.")
            return
        UserMenu().run()

    def run(self):
        if not auth_service.is_admin():
            print_result(False, "Access denied: administrator privileges required.")
            return
        self.menu.run()
