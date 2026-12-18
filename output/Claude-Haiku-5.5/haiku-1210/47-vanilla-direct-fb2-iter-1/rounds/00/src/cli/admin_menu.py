"""Administrator main menu: gateway to all administrator functions."""
from cli.book_menu import BookMenu
from cli.circulation_menu import CirculationMenu
from cli.console import Menu, MenuItem, print_success
from cli.data_menu import DataMenu
from cli.permissions import require_admin
from cli.stats_menu import StatsMenu
from cli.user_admin_menu import UserAdminMenu
from cli.user_menu import UserMenu
from services.auth_service import auth_service


class AdminMenu:
    def __init__(self):
        self.menu = Menu("Administrator Menu", [
            MenuItem("1", "u", "User management", lambda: UserAdminMenu().run()),
            MenuItem("2", "k", "Book management", lambda: BookMenu().run()),
            MenuItem("3", "c", "Circulation management", lambda: CirculationMenu().run()),
            MenuItem("4", "s", "System statistics & charts", lambda: StatsMenu().run()),
            MenuItem("5", "d", "Data import/export, backup & system log", lambda: DataMenu().run()),
            MenuItem("6", "f", "Regular user functions", lambda: UserMenu(nested=True).run()),
            MenuItem("0", "q", "Logout", self.logout),
        ])

    def run(self):
        if not require_admin():
            return
        self.menu.run()

    @staticmethod
    def logout():
        auth_service.logout()
        print_success("You have logged out.")
        return True
