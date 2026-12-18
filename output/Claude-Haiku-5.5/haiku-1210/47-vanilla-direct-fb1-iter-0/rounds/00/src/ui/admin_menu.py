"""Administrator main menu."""

from services.auth_service import auth_service
from ui.admin_submenus import (
    run_backup_menu,
    run_book_management,
    run_circulation_management,
    run_data_menu,
    run_statistics_menu,
    run_user_management,
    show_system_logs,
)
from ui.console import run_menu, show_result
from ui.user_menu import run_user_menu


def run_admin_menu():
    if not auth_service.is_admin():
        show_result(False, "Administrator privileges are required.")
        return
    items = [
        ("1", "um", "User management", run_user_management),
        ("2", "bm", "Book management", run_book_management),
        ("3", "cm", "Circulation management", run_circulation_management),
        ("4", "ss", "System statistics and charts", run_statistics_menu),
        ("5", "de", "Data import / export", run_data_menu),
        ("6", "bk", "Backup and recovery", run_backup_menu),
        ("7", "lg", "System logs", show_system_logs),
        ("8", "uf", "Regular user functions", run_user_menu),
    ]
    title = f"Administrator Menu - {auth_service.current_user['Name']}"
    run_menu(title, items, exit_label="Log out")
