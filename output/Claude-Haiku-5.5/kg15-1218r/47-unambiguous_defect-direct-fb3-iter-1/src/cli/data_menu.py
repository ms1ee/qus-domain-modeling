"""Administrator data menu: export, import, backup and restore."""

from cli.console import ask, confirm, pause, print_banner, print_table
from cli.menu import MenuItem, MenuScreen
from services.auth_service import auth_service
from services.data_service import data_service
from utils.backup import backup_manager


def _operator():
    return auth_service.current_student_id() or "system"


def export_users_flow():
    print_banner("Export Users (CSV)")
    path = data_service.export_users_csv()
    print(f"  Exported to: {path}" if path else "  [FAILED] Export failed. Check the log for details.")
    pause()


def export_books_flow():
    print_banner("Export Books (JSON)")
    path = data_service.export_books_json()
    print(f"  Exported to: {path}" if path else "  [FAILED] Export failed. Check the log for details.")
    pause()


def import_flow():
    print_banner("Import Data (JSON or CSV)")
    print("  Supported: JSON list/object of records, or CSV with a header row.")
    print("  Book records need BookName, BookId, Auth; user records need StudentId, Name, Password.")
    path = ask("Path to the data file")
    if path is None or not path:
        return
    ok, msg = data_service.import_file(path)
    print(f"  [{'SUCCESS' if ok else 'FAILED'}] {msg}")
    pause()


def backup_flow():
    print_banner("Create Database Backup")
    path = backup_manager.backup_database(_operator())
    print(f"  Backup saved to: {path}" if path else "  [FAILED] Backup failed. Check the log for details.")
    pause()


def restore_flow():
    print_banner("Restore Database From Backup")
    backups = backup_manager.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
        pause()
        return
    print_table(["No.", "Backup file"], [[i + 1, p] for i, p in enumerate(backups)])
    choice = ask(
        f"Select backup number (1-{len(backups)})",
        lambda v: (v.isdigit() and 1 <= int(v) <= len(backups), f"Enter a number from 1 to {len(backups)}."),
    )
    if choice is None:
        return
    if not confirm("Restoring replaces the current database. Continue?"):
        print("  Restore cancelled.")
        pause()
        return
    ok = backup_manager.restore_database(backups[int(choice) - 1], _operator())
    print(f"  [{'SUCCESS' if ok else 'FAILED'}] "
          f"{'Database restored.' if ok else 'Restore failed. See messages above and the log.'}")
    pause()


def toggle_auto_backup_flow():
    print_banner("Automatic Backup")
    if backup_manager.is_running():
        if confirm("Automatic backup is running. Stop it?"):
            backup_manager.stop_periodic_backup()
            print("  Automatic backup stopped.")
    else:
        if confirm("Automatic backup is stopped. Start daily backups?"):
            backup_manager.start_periodic_backup()
            print("  Automatic backup started (every 24 hours).")
    pause()


def list_backups_flow():
    print_banner("Backup Files")
    backups = backup_manager.list_backups()
    print_table(["Backup file"], [[p] for p in backups])
    pause()


class DataMenu(MenuScreen):
    """Data import, export and backup menu."""

    title = "Data Import/Export and Backup"

    def build_items(self):
        return [
            MenuItem("1", "e", "Export users to CSV", export_users_flow),
            MenuItem("2", "j", "Export books to JSON", export_books_flow),
            MenuItem("3", "i", "Import data file (JSON/CSV)", import_flow),
            MenuItem("4", "b", "Create database backup", backup_flow),
            MenuItem("5", "r", "Restore from backup", restore_flow),
            MenuItem("6", "a", "Toggle automatic backup", toggle_auto_backup_flow),
            MenuItem("7", "l", "List backup files", list_backups_flow),
        ]
