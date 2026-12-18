"""Administrator menu: user, book, circulation, statistics, data and backup management."""
from cli.book_menu import run_book_management
from cli.circulation_menu import run_circulation_management
from cli.console import Menu, MenuItem
from cli.data_menu import run_backup_menu, run_data_menu
from cli.help_menu import show_help_menu
from cli.stats_menu import generate_charts_action, run_stats_menu, show_full_statistics
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import run_user_management
from services.auth_service import auth_service


def run_admin_menu():
    if not auth_service.require_admin():
        return
    name = auth_service.current_user["Name"]
    menu = Menu(
        f"ADMINISTRATOR MENU - {name}",
        [
            MenuItem("1", "u", "User management", run_user_management),
            MenuItem("2", "k", "Book management", run_book_management),
            MenuItem("3", "c", "Circulation management", run_circulation_management),
            MenuItem("4", "s", "System statistics", run_stats_menu),
            MenuItem("5", "g", "Full statistics report", show_full_statistics),
            MenuItem("6", "h", "Generate statistical charts", generate_charts_action),
            MenuItem("7", "e", "Data import / export", run_data_menu),
            MenuItem("8", "p", "Backup and recovery", run_backup_menu),
            MenuItem("9", "x", "Regular user functions",
                     lambda: run_user_menu(back_label="Back to administrator menu", back_shortcut="b")),
        ],
        back_label="Logout",
        back_shortcut="o",
        help_callback=show_help_menu,
    )
    menu.run()
