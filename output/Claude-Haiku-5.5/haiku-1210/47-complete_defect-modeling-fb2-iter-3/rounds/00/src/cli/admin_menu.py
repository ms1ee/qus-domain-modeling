"""Administrator main menu (level 2 of the menu hierarchy)."""
from cli.book_mgmt_menu import run_book_mgmt_menu
from cli.console import MenuItem, ensure_admin, run_menu
from cli.data_menu import run_data_menu
from cli.system_menu import run_backup_menu, run_circulation_menu, run_stats_menu, show_logs
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import run_user_mgmt_menu


def run_admin_menu() -> None:
    if not ensure_admin():
        return
    items = [
        MenuItem(("1", "u"), "User management", run_user_mgmt_menu),
        MenuItem(("2", "k"), "Book management", run_book_mgmt_menu),
        MenuItem(("3", "c"), "Circulation management", run_circulation_menu),
        MenuItem(("4", "s"), "System statistics and charts", run_stats_menu),
        MenuItem(("5", "d"), "Data import / export", run_data_menu),
        MenuItem(("6", "t"), "Backup and recovery", run_backup_menu),
        MenuItem(("7", "g"), "View system logs", show_logs),
        MenuItem(("8", "r"), "Regular user functions", run_user_menu),
    ]
    run_menu("Administrator Menu", items)
