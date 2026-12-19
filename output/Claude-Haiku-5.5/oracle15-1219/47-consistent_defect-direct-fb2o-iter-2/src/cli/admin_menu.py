"""Administrator menu: user management, circulation, statistics, logs and regular user functions."""

from cli import book_menu, data_menu, user_menu
from cli.console import ask, choose, confirm, print_error, print_info, print_table, print_title, report, run_guarded
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [
    ("student_id", "Student ID"),
    ("name", "Name"),
    ("role", "Role"),
    ("tel", "Contact"),
    ("created", "Created"),
]
LOAN_COLUMNS = [
    ("student_id", "Student ID"),
    ("name", "Name"),
    ("book_id", "Book ID"),
    ("book_name", "Title"),
    ("borrow_time", "Borrowed"),
    ("due_date", "Due date"),
    ("overdue", "Overdue"),
]


def _user_rows(users):
    return [
        {
            "student_id": user.student_id,
            "name": user.name,
            "role": user.role_name,
            "tel": user.tel or "-",
            "created": (user.create_time or "-")[:19],
        }
        for user in users
    ]


def _current_admin_id():
    return auth_service.current_user.student_id if auth_service.current_user else ""


# ----- user management ----------------------------------------------------------------
def list_users_flow():
    users = user_service.get_all_users()
    print_info(f"{len(users)} user(s) registered.")
    print_table(_user_rows(users), USER_COLUMNS)


def find_user_flow():
    sid = ask("Student ID", validate=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_table(_user_rows([user]), USER_COLUMNS)


def add_user_flow():
    print_title("ADD USER ACCOUNT")
    sid = ask("Student ID", validate=validator.validate_student_id)
    if user_service.get_user_by_id(sid) is not None:
        print_error(f"Student ID '{sid}' is already registered.")
        return
    name = ask("Name", validate=validator.validate_name)
    password = ask("Initial password (6-40 characters)", validate=validator.validate_password, secret=True)
    tel = ask("Contact (phone or e-mail)", validate=validator.validate_contact, optional=True)
    is_admin = confirm("Grant administrator privileges?")
    report(*user_service.admin_create_user(sid, name, password, tel or None, is_admin))


def update_user_flow():
    sid = ask("Student ID to update", validate=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_table(_user_rows([user]), USER_COLUMNS)
    choice = choose(
        "UPDATE USER",
        [
            ("1", "n", "Name"),
            ("2", "p", "Password"),
            ("3", "c", "Contact (Enter to clear)"),
            ("0", "x", "Cancel"),
        ],
    )
    if choice == "1":
        value = ask("New name", validate=validator.validate_name)
        report(*user_service.update_user(sid, name=value))
    elif choice == "2":
        value = ask("New password", validate=validator.validate_password, secret=True)
        report(*user_service.update_user(sid, password=value))
    elif choice == "3":
        value = ask("New contact", validate=validator.validate_contact, optional=True)
        report(*user_service.update_user(sid, tel=value))
    else:
        print_info("Update cancelled.")
    auth_service.refresh()


def delete_user_flow():
    sid = ask("Student ID to delete", validate=validator.validate_student_id)
    if sid == _current_admin_id():
        print_error("You cannot delete your own account while logged in.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    if user_service.has_circulation_records(sid):
        print_error("This user has circulation records and cannot be deleted.")
        return
    if not confirm(f"Permanently delete user '{user.name}' ({sid})?"):
        print_info("Deletion cancelled.")
        return
    report(*user_service.delete_user(sid))


def change_role_flow():
    sid = ask("Student ID", validate=validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    if sid == _current_admin_id():
        print_error("You cannot change your own role while logged in.")
        return
    new_role = not user.is_admin
    target = "Administrator" if new_role else "Regular User"
    if not confirm(f"Change the role of {user.name} ({sid}) to {target}?"):
        print_info("Role change cancelled.")
        return
    report(*user_service.set_admin_role(sid, new_role))


def run_user_management():
    while True:
        choice = choose(
            "USER MANAGEMENT",
            [
                ("1", "l", "List all users"),
                ("2", "a", "Add a user account"),
                ("3", "e", "Update user information"),
                ("4", "d", "Delete a user"),
                ("5", "r", "Change user role"),
                ("6", "f", "Find a user"),
                ("0", "x", "Back"),
            ],
        )
        if choice == "0":
            return
        actions = {
            "1": list_users_flow,
            "2": add_user_flow,
            "3": update_user_flow,
            "4": delete_user_flow,
            "5": change_role_flow,
            "6": find_user_flow,
        }
        run_guarded(actions[choice])


# ----- circulation ----------------------------------------------------------------------
def admin_borrow_flow():
    sid = ask("Borrower student ID", validate=validator.validate_student_id)
    bid = ask("Book ID", validate=validator.validate_book_id)
    report(*borrow_service.borrow_book(sid, bid))


def admin_return_flow():
    sid = ask("Borrower student ID", validate=validator.validate_student_id)
    bid = ask("Book ID", validate=validator.validate_book_id)
    report(*borrow_service.return_book(sid, bid))


def admin_reserve_flow():
    sid = ask("Student ID", validate=validator.validate_student_id)
    bid = ask("Book ID", validate=validator.validate_book_id)
    report(*borrow_service.reserve_book(sid, bid))


def list_loans_flow(overdue_only=False):
    loans = borrow_service.get_all_active_loans()
    if overdue_only:
        loans = [loan for loan in loans if loan["overdue"] == "Yes"]
        print_info(f"{len(loans)} overdue loan(s).")
    else:
        print_info(f"{len(loans)} active loan(s).")
    print_table(loans, LOAN_COLUMNS)


def run_circulation_management():
    while True:
        choice = choose(
            "CIRCULATION MANAGEMENT",
            [
                ("1", "b", "Borrow a book for a student"),
                ("2", "r", "Return a book for a student"),
                ("3", "v", "Reserve a book for a student"),
                ("4", "a", "List all active loans"),
                ("5", "o", "List overdue loans"),
                ("0", "x", "Back"),
            ],
        )
        if choice == "0":
            return
        actions = {
            "1": admin_borrow_flow,
            "2": admin_return_flow,
            "3": admin_reserve_flow,
            "4": list_loans_flow,
            "5": lambda: list_loans_flow(overdue_only=True),
        }
        run_guarded(actions[choice])


# ----- statistics -----------------------------------------------------------------------
def show_statistics_report():
    summary = statistics_service.get_summary()
    print_title("SYSTEM STATISTICS")
    if summary is None:
        print_error("Unable to read statistics from the database.")
        return
    print(f"Total books          : {summary['total_books']}")
    print(f"Total users          : {summary['total_users']}")
    print(f"Total copies         : {summary['total_copies']}")
    print(f"Available copies     : {summary['available_copies']}")
    print(f"Current loans        : {summary['active_loans']}")
    print(f"Current reservations : {summary['active_reservations']}")

    print_title("BOOKS WITH INSUFFICIENT STOCK (stock below 5)")
    print_table(
        statistics_service.get_low_stock_books(),
        [("book_id", "Book ID"), ("book_name", "Title"), ("num_storage", "Current stock")],
    )
    print_title("CIRCULATION FREQUENCY (most circulated first)")
    print_table(
        statistics_service.get_circulation_frequency(),
        [("book_id", "Book ID"), ("book_name", "Title"), ("times", "Times circulated")],
    )


def generate_charts_flow():
    paths = statistics_service.generate_charts()
    if not paths:
        print_info("No chart data is available, or chart generation failed.")
        return
    for path in paths:
        print_info(f"Chart saved: {path}")


def run_statistics_menu():
    while True:
        choice = choose(
            "SYSTEM STATISTICS",
            [
                ("1", "r", "Show statistics report"),
                ("2", "c", "Generate charts (PNG)"),
                ("0", "x", "Back"),
            ],
        )
        if choice == "0":
            return
        if choice == "1":
            run_guarded(show_statistics_report)
        elif choice == "2":
            run_guarded(generate_charts_flow)


# ----- operation log ---------------------------------------------------------------------
def view_operation_log(lines=30):
    try:
        with open(FILE_PATHS["operation_log"], "r", encoding="utf-8") as handle:
            content = handle.readlines()[-lines:]
    except FileNotFoundError:
        print_info("No operation log has been written yet.")
        return
    except OSError:
        print_error("The operation log cannot be read. Check file permissions.")
        return
    print_title(f"LAST {len(content)} OPERATION LOG ENTRIES")
    for line in content:
        print(line.rstrip())


# ----- admin main menu -------------------------------------------------------------------
def run_admin_menu():
    if not auth_service.is_admin():
        print_error("Administrator privileges are required.")
        return
    while True:
        if not auth_service.is_admin():
            return
        admin = auth_service.current_user
        choice = choose(
            f"ADMINISTRATOR MENU - {admin.name} ({admin.student_id})",
            [
                ("1", "u", "User management"),
                ("2", "k", "Book management"),
                ("3", "c", "Circulation management"),
                ("4", "s", "System statistics and charts"),
                ("5", "d", "Data import/export and backup"),
                ("6", "r", "Regular user functions"),
                ("7", "g", "View operation log"),
                ("0", "x", "Logout / back to main menu"),
            ],
        )
        if choice == "0":
            return
        if choice == "1":
            run_guarded(run_user_management)
        elif choice == "2":
            run_guarded(book_menu.run_book_menu)
        elif choice == "3":
            run_guarded(run_circulation_management)
        elif choice == "4":
            run_guarded(run_statistics_menu)
        elif choice == "5":
            run_guarded(data_menu.run_data_menu)
        elif choice == "6":
            run_guarded(user_menu.run_user_menu)
        elif choice == "7":
            run_guarded(view_operation_log)
