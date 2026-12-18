"""Administrator menus: user, book, circulation, statistics and data management."""
from config.settings import FILE_PATHS
from cli import user_menu
from cli.console import (
    ADMIN_HELP, ask, ask_secret, confirm, print_book_detail, print_book_table,
    print_error, print_info, print_success, print_table, print_title, run_menu,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.backup_service import backup_service
from services.data_io_service import data_io_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.validators import validator


def _require_admin():
    user = auth_service.current_user
    if user is None or not user.is_admin:
        print_error("Administrator privileges are required for this operation.")
        return False
    return True


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


# ----- user management ------------------------------------------------------------
def _list_users():
    if not _require_admin():
        return None
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.studentId, u.name, "Admin" if u.is_admin else "Regular",
                  u.tel or "-", str(u.createTime or "-")[:19]] for u in users])
    return None


def _add_user():
    if not _require_admin():
        return None
    student_id = ask("New student ID", validator.validate_student_id)
    if student_id is None:
        return None
    name = ask("Name", validator.validate_name)
    if name is None:
        return None
    password = ask_secret("Initial password (6-32 characters)", validator.validate_password)
    if password is None:
        return None
    tel = ask("Contact (optional)", validator.validate_tel, optional=True)
    if tel is None:
        return None
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    if ok and confirm("Grant administrator role to this user?"):
        user_service.set_user_role(student_id, True)
    _report(ok, message)
    return None


def _update_user():
    if not _require_admin():
        return None
    student_id = ask("Student ID to update (/back to cancel)", validator.validate_student_id)
    if student_id is None:
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return None
    print_info(f"Current: {user.studentId} | {user.name} | "
               f"{'Admin' if user.is_admin else 'Regular'} | {user.tel or '-'}")
    name = ask("New name (Enter to keep)", validator.validate_name, optional=True)
    if name is None:
        return None
    password = ask_secret("New password (Enter to keep)", validator.validate_password,
                          optional=True)
    if password is None:
        return None
    tel = ask("New contact (Enter to keep)", validator.validate_tel, optional=True)
    if tel is None:
        return None
    _report(*user_service.update_user(student_id, name or None, password or None,
                                      tel or None))
    return None


def _change_role():
    if not _require_admin():
        return None
    student_id = ask("Student ID (/back to cancel)", validator.validate_student_id)
    if student_id is None:
        return None
    role = ask("Role: 1 = administrator, 0 = regular user", validator.validate_role)
    if role is None:
        return None
    _report(*user_service.set_user_role(student_id, role == "1"))
    return None


def _delete_user():
    if not _require_admin():
        return None
    student_id = ask("Student ID to delete (/back to cancel)", validator.validate_student_id)
    if student_id is None:
        return None
    if user_service.get_user_by_id(student_id) is None:
        print_error("User not found.")
        return None
    if auth_service.current_user.studentId == student_id:
        print_error("You cannot delete the account you are currently logged in with.")
        return None
    if not confirm(f"Delete user {student_id} and their circulation history? This cannot be undone"):
        print_info("Deletion cancelled.")
        return None
    _report(*user_service.delete_user(student_id))
    return None


def user_management_menu():
    if not _require_admin():
        return None
    options = [
        (("1", "list"), "List all users", _list_users),
        (("2", "add"), "Add a user", _add_user),
        (("3", "update"), "Update user information", _update_user),
        (("4", "role"), "Change user privilege level", _change_role),
        (("5", "delete"), "Delete a user", _delete_user),
    ]
    return run_menu("USER MANAGEMENT", options, help_text=ADMIN_HELP)


# ----- book management ------------------------------------------------------------
def _list_books():
    if not _require_admin():
        return None
    print_book_table(book_service.get_all_books())
    return None


def _add_book():
    if not _require_admin():
        return None
    book_name = ask("Book title (1-30 characters)", validator.validate_book_name)
    if book_name is None:
        return None
    book_id = ask("Book ID (ISBN recommended)", validator.validate_book_id)
    if book_id is None:
        return None
    if book_service.get_book_by_id(book_id) is not None:
        print_error(f"Book ID '{book_id}' already exists.")
        return None
    author = ask("Author (1-20 characters)", validator.validate_author)
    if author is None:
        return None
    category = ask("Category (optional, 1-10 characters)", validator.validate_category,
                   optional=True)
    if category is None:
        return None
    publisher = ask("Publisher (optional)", validator.validate_publisher, optional=True)
    if publisher is None:
        return None
    publish_time = ask("Publication date YYYY-MM-DD (optional)", validator.validate_date,
                       optional=True)
    if publish_time is None:
        return None
    stock = ask("Stock quantity (non-negative integer)", validator.validate_stock_quantity)
    if stock is None:
        return None
    _report(*book_service.add_book(book_name, book_id, author, category or None,
                                   publisher or None, publish_time or None, int(stock)))
    return None


def _update_book():
    if not _require_admin():
        return None
    book_id = ask("Book ID to update (/back to cancel)", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return None
    print_book_detail(book)
    print_info("Press Enter to keep the current value of any field.")
    fields = {}
    prompts = [
        ("book_name", "New title", validator.validate_book_name),
        ("auth", "New author", validator.validate_author),
        ("category", "New category", validator.validate_category),
        ("publisher", "New publisher", validator.validate_publisher),
        ("publish_time", "New publication date (YYYY-MM-DD)", validator.validate_date),
        ("num_storage", "New stock quantity", validator.validate_stock_quantity),
    ]
    for key, label, check in prompts:
        value = ask(f"{label} (Enter to keep)", check, optional=True)
        if value is None:
            return None
        if value != "":
            fields[key] = value
    if "num_storage" in fields:
        fields["num_storage"] = int(fields["num_storage"])
    _report(*book_service.update_book(book_id, **fields))
    return None


def _delete_book():
    if not _require_admin():
        return None
    book_id = ask("Book ID to delete (/back to cancel)", validator.validate_book_id)
    if book_id is None:
        return None
    book = book_service.get_book_by_id(book_id)
    if book is None:
        print_error("Book not found.")
        return None
    print_book_detail(book)
    if not confirm("Permanently delete this book? This cannot be undone"):
        print_info("Deletion cancelled.")
        return None
    _report(*book_service.delete_book(book_id))
    return None


def book_management_menu():
    if not _require_admin():
        return None
    options = [
        (("1", "list"), "List all books", _list_books),
        (("2", "add"), "Add a book", _add_book),
        (("3", "update"), "Update a book", _update_book),
        (("4", "delete"), "Delete a book", _delete_book),
        (("5", "search"), "Search books", user_menu.search_books_menu),
        (("6", "status"), "Book status and circulation", user_menu.status_action),
    ]
    return run_menu("BOOK MANAGEMENT", options, help_text=ADMIN_HELP)


# ----- circulation management -----------------------------------------------------
def _all_loans():
    if not _require_admin():
        return None
    loans = borrow_service.get_all_active_loans()
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Status"],
                [[r["student_id"], r["name"], r["book_id"], r["title"], r["borrow_time"],
                  r["due_date"], r["status"]] for r in loans])
    return None


def _overdue_loans():
    if not _require_admin():
        return None
    overdue = [r for r in borrow_service.get_all_active_loans() if r["status"] == "Overdue"]
    print_table(["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due"],
                [[r["student_id"], r["name"], r["book_id"], r["title"], r["borrow_time"],
                  r["due_date"]] for r in overdue])
    return None


def _reservation_queue():
    if not _require_admin():
        return None
    book_id = ask("Book ID (/back to cancel)", validator.validate_book_id)
    if book_id is None:
        return None
    print_table(["Queue #", "Student ID", "Name", "Requested"],
                [[r["queue"], r["student_id"], r["name"], r["requested"]]
                 for r in borrow_service.get_reservation_queue(book_id)])
    return None


def _process_return():
    if not _require_admin():
        return None
    student_id = ask("Reader student ID (/back to cancel)", validator.validate_student_id)
    if student_id is None:
        return None
    book_id = ask("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    _report(*borrow_service.return_book(student_id, book_id))
    return None


def circulation_menu():
    if not _require_admin():
        return None
    options = [
        (("1", "loans"), "View all active loans", _all_loans),
        (("2", "overdue"), "View overdue loans", _overdue_loans),
        (("3", "queue"), "View reservation queue for a book", _reservation_queue),
        (("4", "return"), "Process a return for a reader", _process_return),
    ]
    return run_menu("CIRCULATION MANAGEMENT", options, help_text=ADMIN_HELP)


# ----- statistics -----------------------------------------------------------------
def _overview():
    if not _require_admin():
        return None
    data = stats_service.get_overview()
    print_title("System Overview")
    print(f"  Total books        : {data['books']}")
    print(f"  Total users        : {data['users']}")
    print(f"  Current loans      : {data['loans']}")
    print(f"  Current reservations: {data['reservations']}")
    return None


def _low_stock():
    if not _require_admin():
        return None
    rows = stats_service.get_low_stock_books()
    print_info(f"{len(rows)} book(s) with stock below 3.")
    print_table(["Title", "Book ID", "Stock"],
                [[r["title"], r["book_id"], r["stock"]] for r in rows])
    return None


def _frequency():
    if not _require_admin():
        return None
    rows = stats_service.get_circulation_frequency()
    print_table(["Rank", "Book ID", "Title", "Circulations"],
                [[i, r["book_id"], r["title"], r["times"]] for i, r in enumerate(rows, 1)])
    return None


def _charts():
    if not _require_admin():
        return None
    paths = stats_service.generate_charts()
    if not paths:
        print_info("No chart data available, or chart generation failed (see the log file).")
    for path in paths:
        print_success(f"Chart saved: {path}")
    return None


def stats_menu():
    if not _require_admin():
        return None
    options = [
        (("1", "overview"), "System overview totals", _overview),
        (("2", "lowstock"), "Books with insufficient stock", _low_stock),
        (("3", "frequency"), "Circulation frequency ranking", _frequency),
        (("4", "charts"), "Generate statistical charts (PNG)", _charts),
    ]
    return run_menu("SYSTEM STATISTICS", options, help_text=ADMIN_HELP)


# ----- data management ------------------------------------------------------------
def _export_users():
    if not _require_admin():
        return None
    path = data_io_service.export_users_csv()
    _report(path is not None, f"Users exported to {path}" if path else
            "Export failed. Check file permissions and the log file.")
    return None


def _export_books_json():
    if not _require_admin():
        return None
    path = data_io_service.export_books_json()
    _report(path is not None, f"Books exported to {path}" if path else
            "Export failed. Check file permissions and the log file.")
    return None


def _export_books_csv():
    if not _require_admin():
        return None
    path = data_io_service.export_books_csv()
    _report(path is not None, f"Books exported to {path}" if path else
            "Export failed. Check file permissions and the log file.")
    return None


def _import_file():
    if not _require_admin():
        return None
    kind = ask("Import type: 1 = books, 2 = users", lambda v: (
        v in ("1", "2"), "Enter 1 (books) or 2 (users)."))
    if kind is None:
        return None
    path = ask("Path to a JSON or CSV file (/back to cancel)")
    if path is None:
        return None
    if kind == "1":
        ok, message = data_io_service.import_books(path)
    else:
        ok, message = data_io_service.import_users(path)
    _report(ok, message)
    return None


def _backup_now():
    if not _require_admin():
        return None
    path = backup_service.backup_database()
    _report(path is not None, f"Backup created: {path}" if path else "Backup failed.")
    return None


def _restore_backup():
    if not _require_admin():
        return None
    backups = backup_service.list_backups()
    if not backups:
        print_info("No backup files found in data/backup.")
        return None
    for index, path in enumerate(backups, 1):
        print(f"  {index}. {path}")
    choice = ask("Backup number (/back to cancel)", lambda v: (
        v.isdigit() and 1 <= int(v) <= len(backups), "Enter a valid backup number."))
    if choice is None:
        return None
    if not confirm("Restore the database from this backup? Current data will be replaced "
                   "(a safety backup is created first)"):
        print_info("Restore cancelled.")
        return None
    ok = backup_service.restore_database(backups[int(choice) - 1])
    _report(ok, "Database restored successfully." if ok else "Restore failed. See the log file.")
    return None


def _view_logs():
    if not _require_admin():
        return None
    try:
        with open(FILE_PATHS["log_file"], encoding="utf-8") as handle:
            lines = handle.readlines()[-20:]
    except FileNotFoundError:
        print_error("Log file not found.")
        return None
    except PermissionError:
        print_error("Permission denied while reading the log file.")
        return None
    except OSError as exc:
        print_error(f"Could not read the log file: {exc}")
        return None
    print_title("Recent log entries")
    for line in lines:
        print(line.rstrip())
    return None


def data_menu():
    if not _require_admin():
        return None
    options = [
        (("1", "export-users"), "Export users (CSV)", _export_users),
        (("2", "export-books"), "Export books (JSON)", _export_books_json),
        (("3", "export-csv"), "Export books (CSV)", _export_books_csv),
        (("4", "import"), "Import books or users (JSON/CSV)", _import_file),
        (("5", "backup"), "Back up database now", _backup_now),
        (("6", "restore"), "Restore database from backup", _restore_backup),
        (("7", "logs"), "View recent system log", _view_logs),
    ]
    return run_menu("DATA MANAGEMENT", options, help_text=ADMIN_HELP)


# ----- top-level admin menu -------------------------------------------------------
def run():
    """Show the administrator menu. Returns None when going back, or 'exit'."""
    if not _require_admin():
        return None
    options = [
        (("1", "users"), "User management", user_management_menu),
        (("2", "books"), "Book management", book_management_menu),
        (("3", "circulation"), "Circulation management", circulation_menu),
        (("4", "stats"), "System statistics and charts", stats_menu),
        (("5", "data"), "Data import/export, backup and logs", data_menu),
        (("6", "reader"), "Regular user functions (my account)", user_menu.run),
    ]
    name = auth_service.current_user.name
    return run_menu(f"ADMINISTRATOR MENU - {name}", options,
                    back_label="Back / log out", help_text=ADMIN_HELP)
