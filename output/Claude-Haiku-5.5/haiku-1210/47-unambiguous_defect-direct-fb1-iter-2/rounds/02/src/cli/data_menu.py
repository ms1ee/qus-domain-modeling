"""Data management (administrator): import, export, backup and restore."""
from cli.console import Menu, MenuItem, ask, confirm, error, info, report, require_admin, section, success
from services.data_service import data_service
from services.system_service import system_service


def _export_users():
    path = data_service.export_users_csv()
    if path:
        success(f"Users exported to CSV: {path}")
    else:
        error("User export failed. Check the log file for details.")


def _export_books():
    path = data_service.export_books_json()
    if path:
        success(f"Books exported to JSON: {path}")
    else:
        error("Book export failed. Check the log file for details.")


def _import_books():
    path = ask("Path to a .json or .csv book file")
    result = data_service.import_books(path)
    if result is False:
        error("Book import failed. See the message above.")
    else:
        info(result[1])


def _import_users():
    path = ask("Path to a .json or .csv user file")
    result = data_service.import_users(path)
    if result is False:
        error("User import failed. See the message above.")
    else:
        info(result[1])


def _backup():
    path = system_service.backup_database()
    if path:
        success(f"Backup created: {path}")
    else:
        error("Backup failed. Check the log file for details.")


def _list_backups():
    backups = system_service.list_backups()
    section(f"Available backups: {len(backups)}")
    if not backups:
        info("No backup files found in data/backup.")
    for path in backups:
        print(f"  {path}")


def _restore():
    backups = system_service.list_backups()
    section(f"Available backups: {len(backups)}")
    for path in backups:
        print(f"  {path}")
    path = ask("Backup file name or full path")
    if not confirm("Restoring replaces the current database (a safety copy is made first)."):
        info("Restore cancelled.")
        return
    result = system_service.restore_database(path)
    if result is False:
        error("Restore failed. See the message above.")
    else:
        report(*result)


def run_data_menu():
    if not require_admin():
        return
    Menu(
        "DATA MANAGEMENT",
        [
            MenuItem("1", "e", "Export users to CSV", _export_users),
            MenuItem("2", "x", "Export books to JSON", _export_books),
            MenuItem("3", "i", "Import books (JSON/CSV)", _import_books),
            MenuItem("4", "m", "Import users (JSON/CSV)", _import_users),
            MenuItem("5", "b", "Back up database now", _backup),
            MenuItem("6", "l", "List backups", _list_backups),
            MenuItem("7", "r", "Restore database from backup", _restore),
        ],
    ).run()
    info("Returned from data management.")
