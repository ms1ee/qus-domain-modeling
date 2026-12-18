"""Batch import and export of users and books."""
from cli.console import MenuItem, ensure_admin, read_line, run_menu, show_result
from services.data_io_service import data_io_service


def _ask_path(prompt: str):
    path = read_line(prompt)
    return path or None


def export_users_action():
    if not ensure_admin():
        return None
    show_result(data_io_service.export_users_csv(_ask_path("CSV output path (Enter for default folder): ")))
    return None


def export_books_action():
    if not ensure_admin():
        return None
    show_result(data_io_service.export_books_json(_ask_path("JSON output path (Enter for default folder): ")))
    return None


def import_books_action():
    if not ensure_admin():
        return None
    path = _ask_path("Books file to import (.json or .csv, Enter to cancel): ")
    if path is None:
        return None
    show_result(data_io_service.import_books(path))
    return None


def import_users_action():
    if not ensure_admin():
        return None
    path = _ask_path("Users file to import (.json or .csv, Enter to cancel): ")
    if path is None:
        return None
    show_result(data_io_service.import_users(path))
    return None


def run_data_menu() -> None:
    if not ensure_admin():
        return
    items = [
        MenuItem(("1", "e"), "Export users to CSV", export_users_action),
        MenuItem(("2", "x"), "Export books to JSON", export_books_action),
        MenuItem(("3", "m"), "Import books (JSON/CSV)", import_books_action),
        MenuItem(("4", "i"), "Import users (JSON/CSV)", import_users_action),
    ]
    run_menu("Administrator Menu > Data Import / Export", items)
