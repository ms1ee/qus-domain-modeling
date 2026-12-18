"""Data management menu: charts, backup/restore and periodic backup (administrator)."""

import os

from services.backup_service import backup_service
from ui.console import Menu, MenuItem, ask, confirm, print_title, report_result, require_admin
from utils.chart_generator import chart_generator


def charts_flow():
    if not require_admin():
        return None
    print_title("Generate statistical charts (PNG)")
    paths = chart_generator.generate_all_charts()
    if not paths:
        print("No chart data is available yet, or chart generation failed (see logs).")
        return None
    for path in paths:
        print(f"  Saved: {path}")
    return None


def clean_charts_flow():
    if not require_admin():
        return None
    removed = chart_generator.clean_old_charts()
    print(f"Removed {removed} outdated chart file(s).")
    return None


def backup_flow():
    if not require_admin():
        return None
    print_title("Create database backup")
    ok, message = backup_service.backup_database()
    report_result(ok, message)
    return None


def list_backups_flow():
    if not require_admin():
        return None
    print_title("Available backups")
    backups = backup_service.list_backups()
    if not backups:
        print("  No backup files found in data/backup.")
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    return None


def restore_flow():
    if not require_admin():
        return None
    print_title("Restore database from backup")
    backups = backup_service.list_backups()
    if not backups:
        print("No backup files found in data/backup.")
        return None
    for index, path in enumerate(backups, start=1):
        print(f"  {index}. {os.path.basename(path)}")
    choice = ask("Backup number (or full path to a backup file)")
    if choice.isdigit() and 1 <= int(choice) <= len(backups):
        target = backups[int(choice) - 1]
    else:
        target = choice
    if not confirm("This will overwrite the current database (a safety backup is made first)."):
        print("Restore cancelled.")
        return None
    ok, message = backup_service.restore_database(target)
    report_result(ok, message)
    return None


def periodic_backup_flow():
    if not require_admin():
        return None
    print_title("Periodic automatic backup")
    if backup_service.is_periodic_running():
        print("Periodic backup is already running.")
        return None
    ok, message = backup_service.start_periodic_backup()
    report_result(ok, message)
    return None


def build_data_menu() -> Menu:
    return Menu(
        "DATA MANAGEMENT & CHARTS",
        [
            MenuItem("Generate statistical charts (PNG)", charts_flow, shortcut="ch"),
            MenuItem("Clean outdated chart files", clean_charts_flow, shortcut="cc"),
            MenuItem("Create database backup now", backup_flow, shortcut="bk"),
            MenuItem("List backup files", list_backups_flow, shortcut="lb"),
            MenuItem("Restore database from backup", restore_flow, shortcut="rs"),
            MenuItem("Start periodic automatic backup", periodic_backup_flow, shortcut="pb"),
        ],
    )
