"""Administrator data import/export and backup/recovery menus."""
import os

from cli.console import Menu, ask, banner, pause, show_result, confirm
from services.backup_service import backup_service
from services.import_export_service import import_export_service


def export_users_flow():
    path = import_export_service.export_users_csv()
    if path:
        show_result(True, f"Users exported to CSV: {path}")
    else:
        show_result(False, "User export failed. See the log for details.")
    pause()


def export_books_flow():
    path = import_export_service.export_books_json()
    if path:
        show_result(True, f"Books exported to JSON: {path}")
    else:
        show_result(False, "Book export failed. See the log for details.")
    pause()


def _ask_path(prompt):
    path = ask(prompt)
    return path.strip('"') if path else None


def import_users_flow():
    banner("IMPORT USERS")
    path = _ask_path("Path to a .json or .csv user file (Enter to cancel): ")
    if not path:
        return
    ok, message = import_export_service.import_users(path)
    show_result(ok, message)
    pause()


def import_books_flow():
    banner("IMPORT BOOKS")
    path = _ask_path("Path to a .json or .csv book file (Enter to cancel): ")
    if not path:
        return
    ok, message = import_export_service.import_books(path)
    show_result(ok, message)
    pause()


def data_menu():
    menu = Menu(
        "DATA IMPORT / EXPORT",
        [
            ("u", "Export users (CSV)", export_users_flow),
            ("k", "Export books (JSON)", export_books_flow),
            ("i", "Import users (JSON or CSV)", import_users_flow),
            ("m", "Import books (JSON or CSV)", import_books_flow),
        ],
        help_topic="admin",
    )
    return menu.run()


def backup_now_flow():
    path = backup_service.backup_database()
    if path:
        show_result(True, f"Backup created: {path}")
    else:
        show_result(False, "Backup failed. See the log for details.")
    pause()


def restore_flow():
    banner("RESTORE FROM BACKUP")
    backups = backup_service.list_backups()
    if not backups:
        print("No backups found in data/backup.")
        pause()
        return
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask("Enter the backup number to restore (Enter to cancel): ")
    if not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
        if choice:
            print("Invalid selection.")
        return
    selected = backups[int(choice) - 1]
    if not confirm("Restoring replaces the current database. Continue?"):
        print("Restore cancelled.")
        pause()
        return
    ok = backup_service.restore_database(selected)
    show_result(ok, "Database restored successfully." if ok else "Restore failed.")
    pause()


def backup_menu():
    menu = Menu(
        "BACKUP AND RECOVERY",
        [
            ("n", "Backup now", backup_now_flow),
            ("r", "Restore from a backup", restore_flow),
        ],
        help_topic="admin",
    )
    return menu.run()
