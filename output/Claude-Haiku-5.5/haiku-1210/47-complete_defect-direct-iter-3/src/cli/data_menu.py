"""Data import/export and backup/restore menu (administrators only)."""
from cli.console import ask_text, choose, confirm, pause, print_section, print_table, show_result
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.data_service import data_service
from utils.validators import validator

BACKUP_COLUMNS = [("path", "Backup file")]


def run_data_menu():
    while auth_service.require_admin():
        choice = choose(
            "DATA IMPORT/EXPORT & BACKUP",
            [
                ("e", "Export users to CSV", "export_users"),
                ("j", "Export books to JSON", "export_books_json"),
                ("v", "Export books to CSV", "export_books_csv"),
                ("i", "Import users (JSON or CSV)", "import_users"),
                ("b", "Import books (JSON or CSV)", "import_books"),
                ("k", "Back up database now", "backup"),
                ("r", "Restore database from backup", "restore"),
                ("l", "List backup files", "list_backups"),
            ],
        )
        if choice is None:
            return
        if not auth_service.require_admin():
            print("Administrator rights are required for this action.")
            return
        if choice == "export_users":
            _report_export(data_service.export_users_csv())
        elif choice == "export_books_json":
            _report_export(data_service.export_books_json())
        elif choice == "export_books_csv":
            _report_export(data_service.export_books_csv())
        elif choice == "import_users":
            _import(data_service.import_users)
        elif choice == "import_books":
            _import(data_service.import_books)
        elif choice == "backup":
            path = backup_service.backup_database()
            show_result(path is not None, f"Backup created: {path}" if path else "Backup failed; see the system log.")
        elif choice == "restore":
            _restore_flow()
        elif choice == "list_backups":
            print_table([{"path": p} for p in backup_service.list_backups()], BACKUP_COLUMNS)
            pause()


def _report_export(path):
    if path:
        show_result(True, f"Data exported to {path}")
    else:
        show_result(False, "Export failed. Check the folder permissions and the system log.")


def _import(importer):
    path = ask_text("Path to the JSON or CSV file", required=True)
    if path is None:
        return
    ok, message = importer(path)
    show_result(ok, message)


def _restore_flow():
    print_section("Restore database")
    backups = backup_service.list_backups()
    if backups:
        print_table([{"path": p} for p in backups[:10]], BACKUP_COLUMNS)
    path = ask_text("Full path of the backup file to restore", required=True)
    if path is None:
        return
    print("Restoring replaces ALL current data. A safety backup of the current data is created first.")
    if not confirm("Confirm restore?"):
        show_result(False, "Restore cancelled.")
        return
    ok = backup_service.restore_database(path)
    show_result(ok, "Database restored successfully." if ok else "Restore failed. Check the file and the system log.")
