"""Menu definitions and the top-level application loop."""
from cli import flows
from cli.console import EXIT, Menu, ask, ask_password, print_header, print_result
from cli.help_info import show_help
from services.auth_service import auth_service
from utils.validators import validator


def build_query_menu():
    return Menu("QUERY MENU", [
        ("s", "Search books (title/author/category/ID/publisher)", flows.search_flow),
        ("d", "Book status and circulation", flows.book_status_flow),
        ("m", "My circulation history", flows.history_flow),
    ], help_callback=show_help)


def build_user_menu(title="REGULAR USER MENU"):
    return Menu(title, [
        ("b", "Borrow book", flows.borrow_flow),
        ("r", "Return book", flows.return_flow),
        ("v", "Reserve out-of-stock book", flows.reserve_flow),
        ("x", "Cancel reservation", flows.cancel_reservation_flow),
        ("q", "Query (search, book status, history)", lambda: build_query_menu().run()),
    ], help_callback=show_help)


def build_user_management_menu():
    return Menu("USER MANAGEMENT", [
        ("l", "List users", flows.list_users_flow),
        ("a", "Register new user", flows.register_flow),
        ("u", "Update user information", flows.update_user_flow),
        ("p", "Change user permission (role)", flows.change_role_flow),
        ("d", "Delete user", flows.delete_user_flow),
    ], help_callback=show_help)


def build_book_menu():
    return Menu("BOOK MANAGEMENT", [
        ("l", "List all books", flows.list_books_flow),
        ("a", "Add book", flows.add_book_flow),
        ("u", "Update book", flows.update_book_flow),
        ("d", "Delete book", flows.delete_book_flow),
        ("s", "Search books", flows.search_flow),
        ("t", "Book status", flows.book_status_flow),
    ], help_callback=show_help)


def build_circulation_menu():
    return Menu("CIRCULATION MANAGEMENT", [
        ("o", "View active loans and reservations", flows.circulation_overview_flow),
        ("b", "Borrow book for a student", lambda: flows.on_behalf_of(flows.borrow_flow)),
        ("r", "Return book for a student", lambda: flows.on_behalf_of(flows.return_flow)),
        ("v", "Reserve book for a student", lambda: flows.on_behalf_of(flows.reserve_flow)),
        ("x", "Cancel reservation for a student", lambda: flows.on_behalf_of(flows.cancel_reservation_flow)),
    ], help_callback=show_help)


def build_statistics_menu():
    return Menu("SYSTEM STATISTICS", [
        ("o", "Overview", flows.overview_stats_flow),
        ("l", "Low-stock books", flows.low_stock_flow),
        ("f", "Circulation frequency ranking", flows.frequency_flow),
        ("c", "Generate statistical charts (PNG)", flows.charts_flow),
    ], help_callback=show_help)


def build_data_menu():
    return Menu("DATA AND SYSTEM MANAGEMENT", [
        ("e", "Export users (CSV)", flows.export_users_flow),
        ("x", "Export books (JSON)", flows.export_books_flow),
        ("i", "Import data (JSON/CSV)", flows.import_flow),
        ("b", "Backup database now", flows.backup_now_flow),
        ("r", "Restore database from backup", flows.restore_flow),
        ("l", "View system log (last 30 lines)", flows.view_logs_flow),
        ("t", "Table structure", flows.table_structure_flow),
    ], help_callback=show_help)


def build_admin_menu():
    return Menu("ADMINISTRATOR MENU", [
        ("u", "User management", lambda: build_user_management_menu().run()),
        ("k", "Book management", lambda: build_book_menu().run()),
        ("c", "Circulation management", lambda: build_circulation_menu().run()),
        ("s", "System statistics", lambda: build_statistics_menu().run()),
        ("d", "Data and system management", lambda: build_data_menu().run()),
        ("p", "My account (regular user functions)", lambda: build_user_menu("MY ACCOUNT").run()),
    ], help_callback=show_help)


def login_flow():
    print_header("USER LOGIN")
    sid = ask("Student ID", validator.validate_student_id)
    password = ask_password("Password")
    ok, msg = auth_service.login(sid, password)
    print_result(ok, msg)
    if not ok:
        return None
    try:
        if auth_service.is_admin():
            result = build_admin_menu().run()
        else:
            result = build_user_menu().run()
    finally:
        auth_service.logout()
    return result


def build_main_menu():
    return Menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
        ("l", "User login", login_flow),
        ("g", "User registration", flows.register_flow),
        ("i", "System information", flows.system_info_flow),
        ("h", "Help information", show_help),
        ("e", "Exit system", lambda: EXIT),
    ], help_callback=show_help)


def run_app():
    build_main_menu().run()
    print("\nThank you for using the Library Management System. Goodbye!")
