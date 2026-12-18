"""Backup, recovery, import/export and log viewing for administrators."""
from config.settings import FILE_PATHS
from cli.console import (
    ask,
    confirm,
    guarded,
    print_result,
    print_section,
    require_admin,
    show_menu,
)
from services.backup_service import backup_service
from services.data_io_service import data_io_service

DATA_OPTIONS = [
    ("backup", "b", "Create a database backup now"),
    ("restore", "r", "Restore database from a backup"),
    ("list", "l", "List backup files"),
    ("import_users", "i", "Import users from JSON/CSV"),
    ("import_books", "m", "Import books from JSON/CSV"),
    ("export_users", "u", "Export users to CSV"),
    ("export_books", "x", "Export books to JSON"),
    ("logs", "g", "View recent system log entries"),
]


@guarded
def backup_action():
    path = backup_service.create_backup()
    if path:
        print_result(True, f"Backup created: {path}")
    else:
        print_result(False, "Backup failed. See the system log for details.")


@guarded
def list_backups_action():
    backups = backup_service.list_backups()
    print_section("Backup files")
    if not backups:
        print("  (no backups found)")
    for index, path in enumerate(backups, 1):
        print(f"  {index:>2}. {path}")


@guarded
def restore_action():
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files were found in data/backup.")
        return
    list_backups_action()
    choice = ask("Enter a backup number from the list (or a full file path)")
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        path = backups[int(choice) - 1]
    else:
        path = choice.strip('"')
    if not confirm("Restoring will overwrite the current data. Continue?"):
        print("  Restore cancelled.")
        return
    ok, message = backup_service.restore_backup(path)
    print_result(ok, message)


@guarded
def import_users_action():
    path = ask("Path to a JSON or CSV user file").strip('"')
    ok, message = data_io_service.import_users(path)
    print_result(ok, message)


@guarded
def import_books_action():
    path = ask("Path to a JSON or CSV book file").strip('"')
    ok, message = data_io_service.import_books(path)
    print_result(ok, message)


@guarded
def export_users_action():
    path = ask("Output CSV path (optional, Enter for default)", optional=True)
    result = data_io_service.export_users_csv(path)
    if result:
        print_result(True, f"Users exported to {result}")
    else:
        print_result(False, "Export failed. Check the path and permissions.")


@guarded
def export_books_action():
    path = ask("Output JSON path (optional, Enter for default)", optional=True)
    result = data_io_service.export_books_json(path)
    if result:
        print_result(True, f"Books exported to {result}")
    else:
        print_result(False, "Export failed. Check the path and permissions.")


@guarded
def view_logs_action():
    print_section("Recent system log entries")
    try:
        with open(FILE_PATHS["log_file"], encoding="utf-8") as handle:
            lines = handle.readlines()[-20:]
    except FileNotFoundError:
        print("  No log file has been created yet.")
        return
    except PermissionError:
        print("  Permission denied while reading the log file.")
        return
    except OSError:
        print("  The log file could not be read.")
        return
    for line in lines:
        print("  " + line.rstrip())


def run_data_menu(back_label="Back to administrator menu"):
    if not require_admin():
        return
    actions = {
        "backup": backup_action,
        "restore": restore_action,
        "list": list_backups_action,
        "import_users": import_users_action,
        "import_books": import_books_action,
        "export_users": export_users_action,
        "export_books": export_books_action,
        "logs": view_logs_action,
    }
    while True:
        choice = show_menu("DATA MANAGEMENT", DATA_OPTIONS, back_label=back_label)
        if choice == "back":
            return
        action = actions.get(choice)
        if action is not None:
            action()
