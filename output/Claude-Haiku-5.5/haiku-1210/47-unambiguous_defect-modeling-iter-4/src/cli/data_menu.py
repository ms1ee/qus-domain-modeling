"""Data management (administrator): import/export, backup, restore and logs."""
from config.settings import FILE_PATHS
from cli.menu import Menu, MenuOption
from cli.prompts import ask, confirm, print_result
from services.data_service import data_service


def _ask_path(prompt: str) -> str:
    return ask(prompt).strip().strip('"').strip("'")


def export_users_action():
    path = data_service.export_users_csv()
    if path:
        print_result(True, f"Users exported to CSV: {path}")
    else:
        print_result(False, "User export failed. Check the log for details.")
    return None


def export_books_action():
    path = data_service.export_books_json()
    if path:
        print_result(True, f"Books exported to JSON: {path}")
    else:
        print_result(False, "Book export failed. Check the log for details.")
    return None


def import_users_action():
    path = _ask_path("Path to user file (.json or .csv): ")
    print_result(*data_service.import_users(path))
    return None


def import_books_action():
    path = _ask_path("Path to book file (.json or .csv): ")
    print_result(*data_service.import_books(path))
    return None


def backup_action():
    path = data_service.backup_database()
    if path:
        print_result(True, f"Backup created: {path}")
    else:
        print_result(False, "Backup failed. Check the log for details.")
    return None


def restore_action():
    path = _ask_path("Path to backup file (.db): ")
    if not confirm("Restoring will overwrite the current database. Continue?"):
        print("Restore cancelled.")
        return None
    print_result(*data_service.restore_database(path))
    return None


def view_logs_action():
    try:
        with open(FILE_PATHS["log_file"], "r", encoding="utf-8") as handle:
            lines = handle.readlines()[-20:]
    except FileNotFoundError:
        print("The log file does not exist yet.")
        return None
    except PermissionError:
        print("Permission denied while reading the log file.")
        return None
    except OSError as exc:
        print(f"Cannot read the log file: {exc}")
        return None
    print("--- Last 20 log entries ---")
    for line in lines:
        print(line.rstrip())
    return None


def make_data_menu() -> Menu:
    return Menu(
        "Data Management",
        [
            MenuOption("1", "e", "Export user data (CSV)", export_users_action),
            MenuOption("2", "j", "Export book data (JSON)", export_books_action),
            MenuOption("3", "i", "Import users (JSON or CSV)", import_users_action),
            MenuOption("4", "m", "Import books (JSON or CSV)", import_books_action),
            MenuOption("5", "k", "Back up database", backup_action),
            MenuOption("6", "r", "Restore database from backup", restore_action),
            MenuOption("7", "g", "View recent system log entries", view_logs_action),
        ],
        required_role="admin",
    )
