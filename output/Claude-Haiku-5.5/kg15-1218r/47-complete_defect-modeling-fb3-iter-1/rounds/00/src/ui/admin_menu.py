"""Administrator main menu (level 2 of the navigation)."""

from services.auth_service import auth_service
from ui.circulation_menu import run_circulation_menu
from ui.book_menu import run_book_menu
from ui.data_menu import run_data_menu
from ui.menu import MenuItem, run_menu
from ui.stats_menu import run_stats_menu
from ui.user_admin_menu import run_user_management
from ui.user_menu import run_user_menu


def run_admin_menu():
    user = auth_service.current_user
    if user is None or not user.is_admin:
        print("Permission denied: administrator rights are required.")
        return
    items = [
        MenuItem("User management", run_user_management, "u", admin_only=True),
        MenuItem("Book management", run_book_menu, "k", admin_only=True),
        MenuItem("Circulation management", run_circulation_menu, "c", admin_only=True),
        MenuItem("System statistics", run_stats_menu, "s", admin_only=True),
        MenuItem("Data export/import and backup", run_data_menu, "e", admin_only=True),
        MenuItem("Regular user functions", run_user_menu, "r", admin_only=True),
    ]
    run_menu(f"ADMINISTRATOR MENU - {user.name} ({user.student_id})", items,
             back_label="Logout to previous menu")
