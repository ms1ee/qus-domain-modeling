"""Level-2 menu: statistics, charts, data import/export, backup/restore and logs."""
import os

from cli.common import ask, confirm, pause, print_result, print_rows, print_title, require_role
from cli.menu import Menu, MenuOption
from config.settings import FILE_PATHS
from services.data_io_service import data_io_service
from services.statistics_service import statistics_service
from utils.backup import backup_manager
from utils.chart_generator import chart_generator

STOCK_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 30), ("NumStorage", "Stock", 8)]
FREQ_COLUMNS = [("BookId", "Book ID", 14), ("BookName", "Title", 30), ("Times", "Times", 8)]


class SystemMenu:
    """System-level tools for administrators."""

    def run(self) -> None:
        if not require_role(admin=True):
            return
        Menu("SYSTEM STATISTICS, DATA AND BACKUP", [
            MenuOption("System statistics", self.statistics, "s"),
            MenuOption("Generate statistical charts (PNG)", self.charts, "c"),
            MenuOption("Export data (users / books)", self.export_data, "e"),
            MenuOption("Import data (JSON / CSV)", self.import_data, "i"),
            MenuOption("Create database backup", self.backup, "p"),
            MenuOption("Restore from backup", self.restore, "t"),
            MenuOption("View operation log (last 20 lines)", self.view_log, "g"),
            MenuOption("Clean up old chart files", self.clean_charts, "x"),
        ]).run()

    def statistics(self) -> None:
        summary = statistics_service.get_summary()
        print_title("SYSTEM STATISTICS")
        print(f"  Total books       : {summary['total_books']}")
        print(f"  Total users       : {summary['total_users']}")
        print(f"  Current loans     : {summary['active_loans']}")
        print(f"  Reservations      : {summary['reservations']}")
        print("\nBooks with insufficient stock (fewer than 5 copies):")
        print_rows(statistics_service.get_insufficient_stock(), STOCK_COLUMNS)
        print("\nCirculation frequency (sorted by frequency):")
        print_rows(statistics_service.get_circulation_frequency(), FREQ_COLUMNS)
        pause()

    def charts(self) -> None:
        paths = statistics_service.generate_charts()
        if not paths:
            print_result(False, "No chart data is available or charts could not be saved.")
        for path in paths:
            print_result(True, f"Chart saved: {path}")
        pause()

    def export_data(self) -> None:
        print_title("DATA EXPORT")
        print("  [1] Export users (.csv or .json by file extension)")
        print("  [2] Export books (.json or .csv by file extension)")
        choice = ask("Select: ")
        export_dir = FILE_PATHS["export_dir"]
        if choice == "1":
            path = ask(f"Output file [{os.path.join(export_dir, 'users.csv')}]: ") or os.path.join(export_dir, "users.csv")
            ok, message = data_io_service.export_users(path)
        elif choice == "2":
            path = ask(f"Output file [{os.path.join(export_dir, 'books.json')}]: ") or os.path.join(export_dir, "books.json")
            ok, message = data_io_service.export_books(path)
        else:
            ok, message = False, "Invalid choice."
        print_result(ok, message)
        pause()

    def import_data(self) -> None:
        print_title("DATA IMPORT")
        print("  [1] Import users")
        print("  [2] Import books")
        choice = ask("Select: ")
        if choice not in ("1", "2"):
            print("[Input error] Invalid choice.")
            pause()
            return
        path = ask("Path to a .json or .csv file: ")
        if not path:
            print("[Input error] A file path is required.")
            pause()
            return
        if choice == "1":
            ok, message = data_io_service.import_users(path)
        else:
            ok, message = data_io_service.import_books(path)
        print_result(ok, message)
        pause()

    def backup(self) -> None:
        path = backup_manager.create_backup(verbose=False)
        print_result(path is not None, f"Backup created: {path}" if path else "Backup failed. See the system log.")
        pause()

    def restore(self) -> None:
        backups = backup_manager.list_backups()
        if not backups:
            print_result(False, "No backup files were found in the backup directory.")
            pause()
            return
        print_title("AVAILABLE BACKUPS")
        for number, path in enumerate(backups, start=1):
            print(f"  [{number}] {os.path.basename(path)}")
        choice = ask("Backup number to restore (or Enter to cancel): ")
        if not choice:
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(backups):
            print("[Input error] Invalid backup number.")
            pause()
            return
        if not confirm("Restoring replaces the current data. Continue?"):
            print("Restore cancelled.")
            pause()
            return
        ok, message = backup_manager.restore_backup(backups[int(choice) - 1])
        print_result(ok, message)
        pause()

    def view_log(self) -> None:
        path = FILE_PATHS["operation_log"]
        print_title("OPERATION LOG (last 20 entries)")
        try:
            with open(path, encoding="utf-8") as handle:
                lines = handle.readlines()[-20:]
            for line in lines:
                print(line.rstrip())
            if not lines:
                print("(log is empty)")
        except FileNotFoundError:
            print_result(False, "No operation log has been written yet.")
        except PermissionError:
            print_result(False, "Permission denied while reading the log file.")
        except OSError as exc:
            print_result(False, f"Could not read the log file: {exc}")
        pause()

    def clean_charts(self) -> None:
        removed = chart_generator.clear_old_charts()
        print_result(True, f"Removed {removed} old chart file(s).")
        pause()
