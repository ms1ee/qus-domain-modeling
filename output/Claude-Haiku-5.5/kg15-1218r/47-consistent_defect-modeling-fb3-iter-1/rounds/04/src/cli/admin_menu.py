"""Administrator menu: user, book and circulation management, system tools and regular functions."""
from cli.common import require_role
from cli.menu import Menu, MenuOption
from services.auth_service import auth_service


class AdminMenu:
    """Top-level administrator screen."""

    def run(self) -> None:
        from cli.book_admin_menu import BookManagementMenu
        from cli.circulation_menu import CirculationMenu
        from cli.system_menu import SystemMenu
        from cli.user_admin_menu import UserManagementMenu
        from cli.user_menu import UserMenu

        if not require_role(admin=True):
            return
        name = auth_service.current_user.name
        menu = Menu(
            f"ADMINISTRATOR MENU - {name}",
            [
                MenuOption("User management", lambda: UserManagementMenu().run(), "u"),
                MenuOption("Book management", lambda: BookManagementMenu().run(), "k"),
                MenuOption("Circulation management", lambda: CirculationMenu().run(), "c"),
                MenuOption("System statistics, data and backup", lambda: SystemMenu().run(), "s"),
                MenuOption("Regular user functions", lambda: UserMenu(embedded=True).run(), "f"),
            ],
            back_label="Logout",
        )
        menu.run()
