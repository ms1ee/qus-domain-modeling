"""Data import/export, backup and restore screens for administrators."""
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.data_io_service import data_io_service
from ui.console import ask, confirm, print_error, print_info, print_success, print_title, show_result
from ui.menu import Menu, MenuItem

DATA_MENU_HELP = (
    "Data management\n"
    "  Export users (u): CSV file, password hashes are not exported.\n"
    "  Export books (j): JSON file.\n"
    "  Import (i): JSON or CSV file with user or book records.\n"
    "  Backup now (p): copy of the database in data/backup.\n"
    "  List / restore backups (l, r): restore replaces the current database.\n"
)


class DataMenu:
    """Administrator data management screen."""

    def __init__(self):
        self.menu = Menu(
            "Data Import/Export & Backup",
            [
                MenuItem("Export user data (CSV)", self.export_users, "u"),
                MenuItem("Export book data (JSON)", self.export_books, "j"),
                MenuItem("Import data file (JSON/CSV)", self.import_data, "i"),
                MenuItem("Create backup now", self.backup_now, "p"),
                MenuItem("List backups", self.list_backups, "l"),
                MenuItem("Restore from backup", self.restore, "r"),
            ],
            help_text=DATA_MENU_HELP,
        )

    def run(self):
        if not auth_service.is_admin():
            print_error("Administrator permission is required.")
            return
        self.menu.run()

    def export_users(self):
        path = data_io_service.export_users_csv()
        if path:
            print_success(f"User data exported to {path}")
        else:
            print_error("Export failed. Check the folder permissions and the log file.")

    def export_books(self):
        path = data_io_service.export_books_json()
        if path:
            print_success(f"Book data exported to {path}")
        else:
            print_error("Export failed. Check the folder permissions and the log file.")

    def import_data(self):
        path = ask("Path to a .json or .csv file (b to cancel): ")
        if path.lower() == "b" or not path:
            return
        ok, summary = data_io_service.import_file(path)
        show_result(ok, summary)

    def backup_now(self):
        path = backup_service.create_backup()
        if path:
            print_success(f"Backup created: {path}")
        else:
            print_error("Backup failed. See the log file for details.")

    def list_backups(self):
        backups = backup_service.list_backups()
        if not backups:
            print_info("No backups found.")
            return
        for path in backups:
            print_info(f"  {path}")

    def restore(self):
        backups = backup_service.list_backups()
        if not backups:
            print_info("No backups found.")
            return
        for index, path in enumerate(backups, start=1):
            print_info(f"  {index}. {path}")
        choice = ask("Enter the backup number to restore (b to cancel): ")
        if choice.lower() == "b" or not choice.isdigit() or not (1 <= int(choice) <= len(backups)):
            print_error("No valid backup selected.")
            return
        if not confirm("This replaces the current database. Continue?"):
            print_info("Restore cancelled.")
            return
        ok = backup_service.restore_backup(backups[int(choice) - 1])
        if ok:
            print_success("Database restored. A safety backup of the previous data was created.")
        else:
            print_error("Restore failed. The current data was not changed.")
