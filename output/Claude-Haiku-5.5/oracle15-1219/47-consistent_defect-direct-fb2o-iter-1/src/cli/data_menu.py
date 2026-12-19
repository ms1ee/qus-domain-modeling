"""Administrator data menu: import/export, backup and restore."""
from cli.circulation_menu import _admin_guard
from cli.menu_utils import Menu, MenuItem, confirm, pause, print_result, print_title, prompt
from services.backup_service import backup_service
from services.data_io_service import data_io_service


class DataMenu:
    def __init__(self):
        self.menu = Menu("DATA MANAGEMENT", [
            MenuItem("1", "e", "Export users (CSV or JSON)", self.export_users),
            MenuItem("2", "x", "Export books (JSON or CSV)", self.export_books),
            MenuItem("3", "i", "Import users (JSON or CSV)", self.import_users),
            MenuItem("4", "m", "Import books (JSON or CSV)", self.import_books),
            MenuItem("5", "b", "Create a backup now", self.backup),
            MenuItem("6", "r", "Restore from a backup", self.restore),
            MenuItem("7", "l", "List backup files", self.list_backups),
            MenuItem("0", "q", "Back", None, back=True),
        ])

    def run(self):
        if _admin_guard():
            self.menu.run()

    @staticmethod
    def _format_choice(default):
        value = prompt(f"File format csv/json [{default}]: ").lower() or default
        if value not in ("csv", "json"):
            print("Input error: format must be 'csv' or 'json'.")
            return None
        return value

    def export_users(self):
        print_title("EXPORT USERS")
        fmt = self._format_choice("csv")
        if fmt is not None:
            path = data_io_service.export_users(file_format=fmt)
            if path:
                print_result(True, f"Users exported to {path}")
            else:
                print_result(False, "Export failed. Check the file permissions or logs/system.log.")
        pause()

    def export_books(self):
        print_title("EXPORT BOOKS")
        fmt = self._format_choice("json")
        if fmt is not None:
            path = data_io_service.export_books(file_format=fmt)
            if path:
                print_result(True, f"Books exported to {path}")
            else:
                print_result(False, "Export failed. Check the file permissions or logs/system.log.")
        pause()

    def _import(self, title, importer):
        print_title(title)
        path = prompt("Path to a .json or .csv file (Enter to cancel): ")
        if not path:
            print("Cancelled.")
        elif confirm("Import records from this file?"):
            ok, msg = importer(path)
            print_result(ok, msg)
        else:
            print("Import cancelled.")
        pause()

    def import_users(self):
        self._import("IMPORT USERS", data_io_service.import_users)

    def import_books(self):
        self._import("IMPORT BOOKS", data_io_service.import_books)

    def backup(self):
        print_title("CREATE BACKUP")
        path = backup_service.create_backup()
        if path:
            print_result(True, f"Backup created: {path}")
        else:
            print_result(False, "Backup failed. See logs/system.log.")
        pause()

    def list_backups(self):
        print_title("BACKUP FILES")
        backups = backup_service.list_backups()
        if not backups:
            print("  (no backup files found)")
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {path}")
        pause()

    def restore(self):
        print_title("RESTORE FROM BACKUP")
        backups = backup_service.list_backups()
        if not backups:
            print_result(False, "No backup files found in data/backup.")
            pause()
            return
        for index, path in enumerate(backups, start=1):
            print(f"  [{index}] {path}")
        choice = prompt("Select a backup number (Enter to cancel): ")
        if not choice:
            print("Cancelled.")
            pause()
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
            print_result(False, "Invalid selection.")
            pause()
            return
        selected = backups[int(choice) - 1]
        if not confirm("This overwrites the current database. Continue?"):
            print("Restore cancelled.")
            pause()
            return
        ok, msg = backup_service.restore_backup(selected)
        print_result(ok, msg)
        pause()
