"""Application startup: connection report, background services and the main loop."""
from cli.console import print_header
from cli.menus import main_menu
from config.database_mode import db_mode_manager
from config.settings import CHART_RETENTION_DAYS, DEFAULT_ADMIN_ID, ensure_directories
from services.data_service import data_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_system_event


def startup_report():
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print_header("LIBRARY MANAGEMENT SYSTEM - STARTUP")
    print(f"  Database mode : {mode}")
    print(f"  Database file : {db_manager.db_path}")
    if db_manager.test_connection():
        print("  Connection    : OK")
    else:
        print("  Connection    : FAILED - check the database path and file permissions.")
    for table, columns in db_manager.describe_table_structure().items():
        names = ", ".join(column["name"] for column in columns)
        print(f"  Table {table:<10}: {len(columns)} columns [{names}]")
    print(f"  Default admin : {DEFAULT_ADMIN_ID} (change its default password after first login)")
    removed = chart_generator.clean_old_charts(CHART_RETENTION_DAYS)
    if removed:
        print(f"  Removed {removed} outdated chart file(s).")


def run():
    ensure_directories()
    startup_report()
    data_service.start_auto_backup()
    log_system_event("STARTUP", "application started")
    try:
        main_menu()
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Shutting down.")
    finally:
        data_service.stop_auto_backup()
        db_manager.close_all()
        log_system_event("SHUTDOWN", "application stopped")
        print("Goodbye!")
