"""Administrator menus: user management, book management, circulation, statistics, data and user functions."""
from services.auth_service import auth_service
from services.borrow_service import borrow_service, due_date_of, is_overdue
from services.statistics_service import statistics_service
from services.user_service import user_service
from ui.book_menu import BookManagementMenu, prompt_book_id
from ui.console import (
    ask, ask_password, ask_update, ask_valid, confirm, print_error, print_info, print_success, print_table,
    print_title, show_result,
)
from ui.data_menu import DataMenu
from ui.menu import Menu, MenuItem
from ui.user_menu import UserMenu
from utils.chart_generator import chart_generator
from utils.validators import validator
from config import settings

ADMIN_MENU_HELP = (
    "Administrator menu\n"
    "  User management (m), book management (k), circulation management (c),\n"
    "  system statistics (s), data & backup (e), regular user functions (f), logout (o).\n"
)

USER_MANAGEMENT_HELP = (
    "User management\n"
    "  Users are identified by student ID. You cannot change or delete your own account here.\n"
    "  Deleting a user requires that the user has no active loans or reservations.\n"
)

CIRCULATION_HELP = (
    "Circulation management\n"
    "  Active loans show due dates and overdue status. Return on behalf lets an administrator\n"
    "  return a book for a user.\n"
)


def _current_student_id():
    return auth_service.current_user.studentId if auth_service.current_user else None


class UserManagementMenu:
    """Create, view, update, change the role of and delete user accounts."""

    def __init__(self):
        self.menu = Menu(
            "User Management",
            [
                MenuItem("List all users", self.list_users, "l"),
                MenuItem("Register a new user", self.add_user, "a"),
                MenuItem("View user details", self.view_user, "v"),
                MenuItem("Update user information", self.update_user, "u"),
                MenuItem("Change user permission (role)", self.change_role, "p"),
                MenuItem("Delete a user", self.delete_user, "d"),
            ],
            help_text=USER_MANAGEMENT_HELP,
        )

    def run(self):
        if not auth_service.is_admin():
            print_error("Administrator permission is required.")
            return
        self.menu.run()

    def list_users(self):
        users = user_service.get_all_users()
        print_table(
            ["Student ID", "Name", "Role", "Contact", "Created"],
            [[u.studentId, u.name, "Administrator" if u.is_admin else "Regular user", u.tel, u.createTime]
             for u in users],
        )

    def add_user(self):
        print_title("Register a New User")
        sid = ask_valid("Student ID: ", validator.validate_student_id)
        if sid is None:
            return
        name = ask_valid("Name: ", validator.validate_name)
        if name is None:
            return
        password = ask_password("Password: ")
        ok, error = validator.validate_password(password)
        if not ok:
            print_error(error)
            return
        tel = ask_valid("Contact (optional): ", validator.validate_tel, optional=True)
        if tel is None:
            return
        is_admin = confirm("Grant administrator privileges to this user?")
        ok, message = user_service.create_user(sid, name, password, tel or None, is_admin)
        show_result(ok, message)

    def view_user(self):
        sid = ask_valid("Student ID to view (b to cancel): ", validator.validate_student_id)
        if sid is None:
            return
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return
        print_title(f"User: {user.studentId}")
        print_info(f"Name      : {user.name}")
        print_info(f"Role      : {'Administrator' if user.is_admin else 'Regular user'}")
        print_info(f"Contact   : {user.tel or '-'}")
        print_info(f"Created   : {user.createTime}")
        print_info(f"Updated   : {user.updateTime}")

    def update_user(self):
        sid = ask_valid("Student ID to update (b to cancel): ", validator.validate_student_id)
        if sid is None:
            return
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return
        print_info("Press Enter to keep the current value.")
        name = ask_update("Name", user.name, validator.validate_name)
        password = None
        change_password = ask("Change password? [y/N]: ").lower() in ("y", "yes")
        if change_password:
            password = ask_password("New password: ")
            ok, error = validator.validate_password(password)
            if not ok:
                print_error(error)
                return
        tel = ask_update("Contact", user.tel, validator.validate_tel, clearable=True)
        ok, message = user_service.update_user(sid, name=name, password=password, tel=tel)
        show_result(ok, message)

    def change_role(self):
        sid = ask_valid("Student ID whose role to change (b to cancel): ", validator.validate_student_id)
        if sid is None:
            return
        if sid == _current_student_id():
            print_error("You cannot change your own role.")
            return
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return
        new_admin = not user.is_admin
        target = "administrator" if new_admin else "regular user"
        if not confirm(f"Change {sid} from {'administrator' if user.is_admin else 'regular user'} to {target}?"):
            print_info("Change cancelled.")
            return
        ok, message = user_service.set_user_role(sid, new_admin)
        show_result(ok, message)

    def delete_user(self):
        sid = ask_valid("Student ID to delete (b to cancel): ", validator.validate_student_id)
        if sid is None:
            return
        if sid == _current_student_id():
            print_error("You cannot delete the account you are logged in with.")
            return
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return
        if not confirm(f"Permanently delete user {sid} ({user.name})? This cannot be undone."):
            print_info("Deletion cancelled.")
            return
        ok, message = user_service.delete_user(sid)
        show_result(ok, message)


class CirculationMenu:
    """Administrator view of loans and reservation queues."""

    def __init__(self):
        self.menu = Menu(
            "Circulation Management",
            [
                MenuItem("List active loans", self.list_loans, "l"),
                MenuItem("View reservation queue for a book", self.list_queue, "v"),
                MenuItem("Return a book on behalf of a user", self.return_for_user, "r"),
            ],
            help_text=CIRCULATION_HELP,
        )

    def run(self):
        if not auth_service.is_admin():
            print_error("Administrator permission is required.")
            return
        self.menu.run()

    def list_loans(self):
        loans = borrow_service.get_all_active_loans()
        print_table(
            ["Student ID", "Book ID", "Title", "Borrowed", "Due date", "Status"],
            [[l.studentId, l.bookId, l.bookName, l.borrowTime, due_date_of(l.borrowTime),
              "OVERDUE" if is_overdue(l.borrowTime) else "On loan"] for l in loans],
        )

    def list_queue(self):
        book_id = prompt_book_id("Book ID (b to cancel): ")
        if book_id is None:
            return
        reservations = borrow_service.get_reservations_for_book(book_id)
        print_table(
            ["Queue no.", "Student ID", "Reserved on"],
            [[r.queuePosition, r.studentId, r.reservationTime] for r in reservations],
        )

    def return_for_user(self):
        sid = ask_valid("Student ID (b to cancel): ", validator.validate_student_id)
        if sid is None:
            return
        book_id = prompt_book_id("Book ID (b to cancel): ")
        if book_id is None:
            return
        ok, message = borrow_service.return_book(sid, book_id)
        show_result(ok, message)


def show_statistics():
    """System-wide statistics, with an option to generate PNG charts."""
    summary = statistics_service.get_summary()
    if summary is None:
        print_error("Unable to load statistics right now.")
        return
    print_title("System Statistics")
    print_info(f"Total books        : {summary['total_books']}")
    print_info(f"Total users        : {summary['total_users']}")
    print_info(f"Current loans      : {summary['active_loans']}")
    print_info(f"Current reservations: {summary['reservations']}")
    print_info(f"\nInsufficient stock (fewer than {settings.LOW_STOCK_THRESHOLD} in stock):")
    print_table(
        ["Book ID", "Title", "Stock"],
        [[r["BookId"], r["BookName"], r["NumStorage"]] for r in summary["low_stock"]],
    )
    print_info("\nCirculation frequency (most circulated first):")
    print_table(
        ["Book ID", "Title", "Times circulated"],
        [[r["BookId"], r["BookName"], r["times"]] for r in summary["frequency"]],
    )
    if confirm("Generate statistical charts (PNG in data/charts)?"):
        paths = chart_generator.generate_all()
        if paths:
            for path in paths:
                print_success(f"Chart saved: {path}")
        else:
            print_error("No charts were generated.")


class AdminMenu:
    """Top-level administrator menu."""

    def __init__(self):
        self.menu = Menu(
            "Administrator Menu",
            [
                MenuItem("User management", UserManagementMenu().run, "m"),
                MenuItem("Book management", BookManagementMenu().run, "k"),
                MenuItem("Circulation management", CirculationMenu().run, "c"),
                MenuItem("System statistics", self._statistics, "s"),
                MenuItem("Data import/export & backup", DataMenu().run, "e"),
                MenuItem("Regular user functions", UserMenu(allow_logout=False).run, "f"),
                MenuItem("Logout", self.logout, "o"),
            ],
            help_text=ADMIN_MENU_HELP,
        )

    def run(self):
        if not auth_service.is_admin():
            print_error("Administrator permission is required.")
            return
        self.menu.run()

    def _statistics(self):
        show_statistics()

    def logout(self):
        auth_service.logout()
        print_success("You have been logged out.")
        return True
