"""Administrator menus: users, books, circulation, statistics and data management."""
import os

from cli.ui import (CancelInput, ask, ask_new_password, ask_optional_update, ask_validated,
                    choose, confirm, print_books, print_error, print_header, print_info,
                    print_loans, print_table, prompt_new_user_details, report)
from cli.user_menu import UserMenu
from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.import_export_service import import_export_service
from services.query_service import query_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator

ADMIN_OPTIONS = [
    ("u", "User management"),
    ("k", "Book management"),
    ("c", "Circulation management"),
    ("s", "System statistics and charts"),
    ("d", "Data import/export and backup"),
    ("r", "Regular user functions"),
    ("x", "Logout"),
]
USER_MGMT_OPTIONS = [
    ("l", "List all users"),
    ("a", "Register new user"),
    ("v", "View user details"),
    ("u", "Update user information"),
    ("p", "Change user permission"),
    ("d", "Delete user"),
]
BOOK_MGMT_OPTIONS = [
    ("a", "Add book"),
    ("u", "Update book"),
    ("d", "Delete book"),
    ("s", "Search books"),
    ("t", "Book status"),
    ("l", "List all books"),
]
CIRCULATION_OPTIONS = [
    ("l", "List active loans"),
    ("o", "List overdue loans"),
    ("w", "Borrow a book for a user"),
    ("r", "Return a book for a user"),
]
STATS_OPTIONS = [
    ("s", "Show statistics"),
    ("c", "Generate circulation bar chart"),
    ("p", "Generate category pie chart"),
]
DATA_OPTIONS = [
    ("e", "Export users (CSV)"),
    ("j", "Export books (JSON)"),
    ("y", "Export books (CSV)"),
    ("i", "Import users (JSON/CSV)"),
    ("m", "Import books (JSON/CSV)"),
    ("k", "Backup database now"),
    ("t", "Restore database from backup"),
    ("l", "List backup files"),
]


def _operator_id() -> str | None:
    return auth_service.current_student_id()


class AdminMenu:
    def run(self) -> None:
        handlers = [self.user_management, self.book_management, self.circulation_management,
                    self.statistics, self.data_management, self.regular_functions]
        while True:
            if not auth_service.is_admin():
                print_error("Administrator permission required.")
                return
            user = auth_service.current_user
            index = choose(f"ADMINISTRATOR MENU - {user.name} ({user.student_id})", ADMIN_OPTIONS)
            if index is None or index == 6:
                return
            self._dispatch(handlers[index])

    @staticmethod
    def _dispatch(handler) -> None:
        if not auth_service.is_admin():
            print_error("Administrator permission required.")
            return
        try:
            handler()
        except CancelInput:
            print_info("Action cancelled.")

    def _submenu(self, title: str, options: list[tuple[str, str]], actions: list) -> None:
        while True:
            index = choose(title, options)
            if index is None:
                return
            self._dispatch(actions[index])

    # ----- user management -----
    def user_management(self) -> None:
        self._submenu("USER MANAGEMENT", USER_MGMT_OPTIONS, [
            self._list_users, self._register_user, self._view_user,
            self._update_user, self._change_permission, self._delete_user,
        ])

    def _list_users(self) -> None:
        users = user_service.get_all_users()
        print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                    [[u.student_id, u.name, u.role, u.tel, u.create_time] for u in users])

    def _register_user(self) -> None:
        sid, name, password, tel = prompt_new_user_details()
        is_admin = confirm("Grant administrator role to this user?")
        ok, message = user_service.create_user_by_admin(sid, name, password, tel, is_admin, _operator_id())
        report(ok, message)

    def _view_user(self) -> None:
        sid = ask_validated("Student ID", validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return
        print(f"Student ID : {user.student_id}")
        print(f"Name       : {user.name}")
        print(f"Role       : {user.role}")
        print(f"Contact    : {user.tel or '-'}")
        print(f"Created    : {user.create_time}")
        print(f"Updated    : {user.update_time}")

    def _update_user(self) -> None:
        sid = ask_validated("Student ID", validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return
        print_info(f"Current name: {user.name}, contact: {user.tel or '-'}")
        name = ask_optional_update("New name", validator.validate_name)
        tel = ask_optional_update("New contact", validator.validate_tel)
        password = ask_new_password() if confirm("Change the password?") else None
        ok, message = user_service.update_user(sid, name=name, tel=tel, password=password,
                                               operator_id=_operator_id())
        report(ok, message)

    def _change_permission(self) -> None:
        sid = ask_validated("Student ID", validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return
        print_info(f"Current role of {sid}: {user.role}")
        if user.is_administrator:
            make_admin = not confirm(f"Revoke administrator role from {sid}?")
        else:
            make_admin = confirm(f"Grant administrator role to {sid}?")
        ok, message = user_service.set_permission(sid, make_admin, _operator_id())
        report(ok, message)

    def _delete_user(self) -> None:
        sid = ask_validated("Student ID to delete", validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return
        if not confirm(f"Permanently delete user '{sid}' ({user.name})?"):
            print_info("Deletion cancelled.")
            return
        ok, message = user_service.delete_user(sid, _operator_id())
        report(ok, message)

    # ----- book management -----
    def book_management(self) -> None:
        self._submenu("BOOK MANAGEMENT", BOOK_MGMT_OPTIONS, [
            self._add_book, self._update_book, self._delete_book,
            self._search_books, lambda: UserMenu().book_status(), self._list_books,
        ])

    def _list_books(self) -> None:
        print_books(book_service.get_all_books())

    def _add_book(self) -> None:
        print_header("ADD NEW BOOK")

        def check_new_id(value: str) -> tuple[bool, str]:
            ok, message = validator.validate_book_id(value)
            if ok and book_service.get_book_by_id(value) is not None:
                return False, f"Book ID '{value}' already exists."
            return ok, message

        title = ask_validated("Book title", validator.validate_book_title)
        book_id = ask_validated("Book ID", check_new_id)
        author = ask_validated("Author", validator.validate_author)
        category = ask_validated("Category (optional)", validator.validate_category, optional=True)
        publisher = ask_validated("Publisher (optional)", validator.validate_publisher, optional=True)
        publish_time = ask_validated("Publication date YYYY-MM-DD (optional)",
                                     validator.validate_publish_time, optional=True)
        stock = ask_validated("Stock quantity", validator.validate_stock)
        ok, message = book_service.add_book(title, book_id, author, category or None,
                                            publisher or None, publish_time or None, int(stock))
        report(ok, message)

    def _update_book(self) -> None:
        book_id = ask_validated("Book ID to update", validator.validate_book_id)
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_error("Book not found.")
            return
        print_info(f"Current: '{book.title}' by {book.author}, stock {book.stock_quantity}, "
                   f"available {book.available_quantity}")
        title = ask_optional_update("New title", validator.validate_book_title)
        author = ask_optional_update("New author", validator.validate_author)
        category = ask_optional_update("New category", validator.validate_category)
        publisher = ask_optional_update("New publisher", validator.validate_publisher)
        publish_time = ask_optional_update("New publication date (YYYY-MM-DD)",
                                           validator.validate_publish_time)
        stock = ask_optional_update("New stock quantity", validator.validate_stock)
        ok, message = book_service.update_book(
            book_id, book_name=title, auth=author, category=category, publisher=publisher,
            publish_time=publish_time, num_storage=int(stock) if stock else None)
        report(ok, message)

    def _delete_book(self) -> None:
        book_id = ask_validated("Book ID to delete", validator.validate_book_id)
        book = book_service.get_book_by_id(book_id)
        if book is None:
            print_error("Book not found.")
            return
        if not confirm(f"Permanently delete '{book.title}' ({book.book_id})?"):
            print_info("Deletion cancelled.")
            return
        ok, message = book_service.delete_book(book_id)
        report(ok, message)

    def _search_books(self) -> None:
        UserMenu().search()

    # ----- circulation management -----
    def circulation_management(self) -> None:
        self._submenu("CIRCULATION MANAGEMENT", CIRCULATION_OPTIONS, [
            self._active_loans, self._overdue_loans, self._borrow_for_user, self._return_for_user,
        ])

    def _active_loans(self) -> None:
        print_loans(query_service.get_active_loans())

    def _overdue_loans(self) -> None:
        print_loans(query_service.get_overdue_loans())

    def _borrow_for_user(self) -> None:
        sid = ask_validated("Student ID", validator.validate_student_id)
        book_id = ask_validated("Book ID", validator.validate_book_id)
        ok, message = borrow_service.borrow_book(sid, book_id)
        report(ok, message)

    def _return_for_user(self) -> None:
        sid = ask_validated("Student ID", validator.validate_student_id)
        book_id = ask_validated("Book ID", validator.validate_book_id)
        ok, message = borrow_service.return_book(sid, book_id)
        report(ok, message)

    # ----- statistics -----
    def statistics(self) -> None:
        self._submenu("SYSTEM STATISTICS", STATS_OPTIONS, [
            self._show_statistics, self._bar_chart, self._pie_chart,
        ])

    def _show_statistics(self) -> None:
        stats = query_service.get_statistics()
        print_header("OVERVIEW")
        print(f"Total book titles : {stats['total_titles']}")
        print(f"Total book copies : {stats['total_copies']}")
        print(f"Total users       : {stats['total_users']}")
        print(f"Current loans     : {stats['active_loans']}")
        print(f"Reservations      : {stats['reservations']}")
        print_header(f"LOW STOCK (fewer than {LOW_STOCK_THRESHOLD} copies)")
        print_table(["Title", "Book ID", "Stock"],
                    [[i["title"], i["book_id"], i["stock"]] for i in stats["low_stock"]])
        print_header("CIRCULATION FREQUENCY (most circulated first)")
        print_table(["Title", "Book ID", "Times circulated"],
                    [[i["title"], i["book_id"], i["count"]] for i in stats["frequency"]])

    def _bar_chart(self) -> None:
        stats = query_service.get_statistics()
        data = {item["title"]: item["count"] for item in stats["frequency"][:10]}
        path = chart_generator.bar_chart(data, "Circulation frequency (top 10)", "circulation_frequency")
        report(path is not None, f"Bar chart saved to {path}" if path else "No data to chart or chart failed.")

    def _pie_chart(self) -> None:
        stats = query_service.get_statistics()
        path = chart_generator.pie_chart(stats["category_distribution"], "Books by category",
                                         "category_distribution")
        report(path is not None, f"Pie chart saved to {path}" if path else "No data to chart or chart failed.")

    # ----- data management -----
    def data_management(self) -> None:
        self._submenu("DATA IMPORT / EXPORT / BACKUP", DATA_OPTIONS, [
            self._export_users, self._export_books_json, self._export_books_csv,
            self._import_users, self._import_books, self._backup_now,
            self._restore_backup, self._list_backups,
        ])

    @staticmethod
    def _export_path(default_name: str) -> str:
        default = os.path.join(FILE_PATHS["data_dir"], "export", default_name)
        raw = ask(f"Output file path (blank = {default})", allow_empty=True)
        return raw or default

    def _export_users(self) -> None:
        ok, message = import_export_service.export_users_csv(self._export_path("users.csv"))
        report(ok, message)

    def _export_books_json(self) -> None:
        ok, message = import_export_service.export_books_json(self._export_path("books.json"))
        report(ok, message)

    def _export_books_csv(self) -> None:
        ok, message = import_export_service.export_books_csv(self._export_path("books.csv"))
        report(ok, message)

    def _import_users(self) -> None:
        path = ask("Path to user file (.json or .csv)")
        ok, message = import_export_service.import_users(path)
        report(ok, message)

    def _import_books(self) -> None:
        path = ask("Path to book file (.json or .csv)")
        ok, message = import_export_service.import_books(path)
        report(ok, message)

    def _backup_now(self) -> None:
        path = backup_service.create_backup()
        report(path is not None, f"Backup created: {path}" if path else "Backup failed. See logs.")

    def _list_backups(self) -> None:
        backups = backup_service.list_backups()
        if not backups:
            print_info("No backup files found.")
        for path in backups:
            print(path)

    def _restore_backup(self) -> None:
        backups = backup_service.list_backups()
        for number, path in enumerate(backups, start=1):
            print(f"  {number}. {path}")
        path = ask("Backup file path (or number from the list above)")
        if path.isdigit() and 1 <= int(path) <= len(backups):
            path = backups[int(path) - 1]
        if not confirm("Restoring replaces the current database. Continue?"):
            print_info("Restore cancelled.")
            return
        ok, message = backup_service.restore_backup(path)
        report(ok, message)

    # ----- regular user functions -----
    def regular_functions(self) -> None:
        UserMenu().run()
