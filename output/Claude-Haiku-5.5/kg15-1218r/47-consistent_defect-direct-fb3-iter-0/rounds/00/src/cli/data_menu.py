"""Data management (administrator): backup, restore, import and export."""
from cli.console import ask_field, confirm, print_section, print_table, read_input, run_menu
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.data_io_service import data_io_service
from utils.validators import validator

DATA_OPTIONS = [
    ("1", "cb", "Create a backup now"),
    ("2", "lb", "List backups"),
    ("3", "rb", "Restore from a backup"),
    ("4", "iu", "Import users (JSON/CSV)"),
    ("5", "ib", "Import books (JSON/CSV)"),
    ("6", "eu", "Export users (JSON/CSV)"),
    ("7", "eb", "Export books (JSON/CSV)"),
]


def _require_admin():
    if not auth_service.require_admin():
        print("  Permission denied: administrator access is required.")
        return False
    return True


def _create_backup():
    path = backup_service.create_backup()
    print(f"  Backup created: {path}" if path else "  Backup failed. See logs/system.log for details.")


def _list_backups():
    backups = backup_service.list_backups()
    print_section(f"Backups in data/backup ({len(backups)})")
    for index, path in enumerate(backups, start=1):
        print(f"  [{index}] {path}")
    if not backups:
        print("  (no backups found)")


def _restore_backup():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backups available.")
        return
    _list_backups()
    choice = read_input("Enter the backup number to restore (0 to cancel): ")
    if not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
        print("  Restore cancelled.")
        return
    if not confirm("Restoring will overwrite the current database (a safety copy is made first). Continue"):
        print("  Restore cancelled.")
        return
    ok = backup_service.restore_backup(backups[int(choice) - 1])
    print("  Database restored successfully." if ok else "  Restore failed. See logs/system.log.")


def _import_users():
    path = ask_field("Path to user file (.json or .csv)", validator.validate_file_path)
    _ok, message = data_io_service.import_users(path)
    print(f"  {message}")


def _import_books():
    path = ask_field("Path to book file (.json or .csv)", validator.validate_file_path)
    _ok, message = data_io_service.import_books(path)
    print(f"  {message}")


def _export(kind):
    fmt = read_input("Export format [json/csv] (default json): ").lower() or "json"
    if fmt not in ("json", "csv"):
        print("  Unsupported format.")
        return
    path = data_io_service.default_export_path(kind, fmt)
    if kind == "users":
        _ok, message = data_io_service.export_users(path)
    else:
        _ok, message = data_io_service.export_books(path)
    print(f"  {message}")


def run_data_menu():
    if not _require_admin():
        return
    handlers = {
        "1": _create_backup,
        "2": _list_backups,
        "3": _restore_backup,
        "4": _import_users,
        "5": _import_books,
        "6": lambda: _export("users"),
        "7": lambda: _export("books"),
    }
    run_menu("DATA MANAGEMENT", DATA_OPTIONS, handlers)
