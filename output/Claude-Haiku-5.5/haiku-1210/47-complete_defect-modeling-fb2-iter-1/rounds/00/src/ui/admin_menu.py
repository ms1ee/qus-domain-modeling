"""Administrator main menu and its sub-menus."""
from ui.book_admin import build_book_menu
from ui.circulation_ui import build_circulation_menu
from ui.console import Menu
from ui.data_admin import build_data_menu, build_stats_menu
from ui.user_admin import build_user_admin_menu
from ui.user_menu import build_user_menu


def _submenu(factory):
    def action():
        factory().run()
        return None

    return action


def _regular_functions():
    build_user_menu(as_regular=False).run()
    return None


def build_admin_menu():
    menu = Menu("Administrator Menu")
    menu.add("1", "u", "User management", _submenu(build_user_admin_menu))
    menu.add("2", "k", "Book management", _submenu(build_book_menu))
    menu.add("3", "c", "Circulation management", _submenu(build_circulation_menu))
    menu.add("4", "s", "System statistics", _submenu(build_stats_menu))
    menu.add("5", "d", "Data management and backup", _submenu(build_data_menu))
    menu.add("6", "m", "Regular user functions", _regular_functions)
    menu.add("0", "o", "Logout", lambda: "logout")
    return menu
