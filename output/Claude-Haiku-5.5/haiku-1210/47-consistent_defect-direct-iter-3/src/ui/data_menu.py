"""Data tools: import/export of users and books, backups and restore."""
from services.backup_service import backup_service
from services.data_io_service import data_io_service
from ui.console import ask, choose, confirm, press_enter, run_action


def _show(result):
    _, message = result
    print(f"  {message}")


def _export_users():
    path = ask("Output file (.csv or .json; blank = default in data/export)", optional=True)
    if path is None:
        return
    _show(data_io_service.export_users(path or None))


def _export_books():
    path = ask("Output file (.json or .csv; blank = default in data/export)", optional=True)
    if path is None:
        return
    _show(data_io_service.export_books(path or None))


def _import_users():
    path = ask("File to import (.json or .csv)")
    if path is None:
        return
    _show(data_io_service.import_users(path))


def _import_books():
    path = ask("File to import (.json or .csv)")
    if path is None:
        return
    _show(data_io_service.import_books(path))


def _backup():
    path = backup_service.create_backup()
    print(f"  Backup created: {path}" if path else "  Backup failed; see logs/system.log.")


def _list_backups():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups found in data/backup.")
    for item in backups:
        print(f"  {item}")
    press_enter()


def _restore():
    path = ask("Backup file to restore (.db)")
    if path is None:
        return
    if not confirm("This replaces the current database (a safety backup is made first)."):
        print("  Restore cancelled.")
        return
    if backup_service.restore_backup(path):
        print("  Database restored successfully.")
    else:
        print("  Restore failed. The file may be missing or not a valid library backup.")


def run_data_menu():
    while True:
        choice = choose("DATA IMPORT / EXPORT & BACKUP", [
            ("1", "u", "Export users"),
            ("2", "o", "Export books"),
            ("3", "i", "Import users (JSON/CSV)"),
            ("4", "m", "Import books (JSON/CSV)"),
            ("5", "b", "Create database backup"),
            ("6", "l", "List backups"),
            ("7", "r", "Restore from backup"),
            ("0", "x", "Back to previous menu"),
        ])
        if choice == "0":
            return
        actions = {
            "1": _export_users,
            "2": _export_books,
            "3": _import_users,
            "4": _import_books,
            "5": _backup,
            "6": _list_backups,
            "7": _restore,
        }
        run_action(actions[choice])
