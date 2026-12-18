"""Administrator menu: access to all management areas and regular user functions."""
from cli.book_management_menu import BookManagementMenu
from cli.circulation_menu import CirculationMenu
from cli.data_menu import DataMenu
from cli.menu import Menu, MenuItem
from cli.statistics_menu import StatisticsMenu
from cli.user_management_menu import UserManagementMenu
from cli.user_menu import UserMenu


class AdminMenu:
    def __init__(self) -> None:
        self.menu = Menu(
            "ADMINISTRATOR MENU",
            [
                MenuItem("1", "User management", lambda: UserManagementMenu().run(), "u"),
                MenuItem("2", "Book management", lambda: BookManagementMenu().run(), "k"),
                MenuItem("3", "Circulation management", lambda: CirculationMenu().run(), "c"),
                MenuItem("4", "System statistics and charts", lambda: StatisticsMenu().run(), "t"),
                MenuItem("5", "Data import/export and backup", lambda: DataMenu().run(), "d"),
                MenuItem("6", "Regular user functions", lambda: UserMenu().run(), "f"),
            ],
            help_topic="admin",
            back_label="Logout",
            admin_only=True,
        )

    def run(self) -> None:
        self.menu.run()
