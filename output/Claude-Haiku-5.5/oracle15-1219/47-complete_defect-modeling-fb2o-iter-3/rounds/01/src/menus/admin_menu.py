"""Administrator menu: user management, circulation, statistics and data functions."""
from menus.base_menu import (
    ask, ask_change, ask_password, confirm, pause, print_header, print_result, print_table, run_menu,
)
from menus.book_menu import run_book_menu
from menus.data_menu import run_data_menu
from menus.user_menu import run_user_menu
from services.auth_service import auth_service
from services.query_service import query_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.validators import validator


def _require_admin():
    if not auth_service.is_admin():
        print("  [X] Administrator privileges are required.")
        pause()
        return False
    return True


def _admin_id():
    return auth_service.actor_id()


# ----- user management ------------------------------------------------------
def list_users_action():
    if not _require_admin():
        return
    users = user_service.get_all_users()
    for user in users:
        user["Role"] = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
    print_header(f"ALL USERS ({len(users)})")
    print_table(users, [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                        ("tel", "Contact"), ("CreateTime", "Created")])
    pause()


def view_user_action():
    if not _require_admin():
        return
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    print_header("USER DETAILS")
    if user is None:
        print("  [X] User not found.")
    else:
        print(f"  Student ID : {user['StudentId']}")
        print(f"  Name       : {user['Name']}")
        print(f"  Role       : {'Administrator' if int(user.get('IsAdmin') or 0) == 1 else 'Regular user'}")
        print(f"  Contact    : {user.get('tel') or '-'}")
        print(f"  Created    : {user.get('CreateTime')}")
        print(f"  Updated    : {user.get('UpdateTime')}")
        loans = query_service.get_active_loans(sid)
        print(f"  Books on loan: {len(loans)}")
    pause()


def add_user_action():
    if not _require_admin():
        return
    print_header("ADD USER")
    sid = ask("Student ID (letters/digits, max 20)", validator.validate_student_id)
    if sid is None:
        return
    name = ask("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return
    password = ask_password("Password", validator.validate_password)
    tel = ask("Contact phone/email (optional)", validator.validate_tel, optional=True)
    if tel is None:
        return
    print_result(*user_service.register_user(sid, name, password, tel or None))
    pause()


def edit_user_action():
    if not _require_admin():
        return
    sid = ask("Student ID of the user to edit", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        pause()
        return
    name = ask_change("Name", user["Name"], validator.validate_name)
    tel = ask_change("Contact", user.get("tel"), validator.validate_tel, clearable=True)
    password = None
    if confirm("Change the password?"):
        password = ask_password("New password", validator.validate_password)
    if name is None and tel is None and password is None:
        print_result(False, "No changes were made.")
        pause()
        return
    print_result(*user_service.update_user(sid, name=name, password=password, tel=tel))
    pause()


def delete_user_action():
    if not _require_admin():
        return
    sid = ask("Student ID of the user to delete", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        pause()
        return
    if not confirm(f"Delete user {sid} ({user['Name']})? Their history will be removed. This cannot be undone."):
        print("  Deletion cancelled.")
        pause()
        return
    print_result(*user_service.delete_user(sid))
    pause()


def privilege_action():
    if not _require_admin():
        return
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        pause()
        return
    current = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
    print(f"  Current role: {current}")
    choice = ask("New role (1 = administrator, 0 = regular user)",
                 lambda v: (v in ("0", "1"), "Enter 1 or 0."))
    if choice is None:
        return
    is_admin = choice == "1"
    if not confirm(f"Change role of {sid} to {'administrator' if is_admin else 'regular user'}?"):
        print("  Change cancelled.")
        pause()
        return
    print_result(*user_service.set_privilege(sid, is_admin, actor_id=_admin_id()))
    pause()


def run_user_management():
    if not _require_admin():
        return
    run_menu(
        "USER MANAGEMENT",
        [
            ("l", "List all users", list_users_action),
            ("v", "View user details", view_user_action),
            ("a", "Add user", add_user_action),
            ("e", "Edit user information", edit_user_action),
            ("d", "Delete user", delete_user_action),
            ("p", "Change privilege (admin rights)", privilege_action),
        ],
        back_label="Back to admin menu",
    )


# ----- circulation ----------------------------------------------------------
def circulation_management_action():
    if not _require_admin():
        return
    loans = query_service.get_all_active_loans()
    print_header(f"ACTIVE LOANS ({len(loans)})")
    print_table(loans, [("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
                        ("BorrowTime", "Borrowed"), ("DueDate", "Due date"), ("Status", "Status")])
    reservations = query_service.get_reservations()
    print_header(f"RESERVATION QUEUES ({len(reservations)})")
    print_table(reservations, [("BookId", "Book ID"), ("BookName", "Title"),
                               ("QueuePosition", "Queue #"), ("StudentId", "Student ID")])
    pause()


# ----- statistics -----------------------------------------------------------
def statistics_action():
    if not _require_admin():
        return
    stats = query_service.get_statistics()
    print_header("SYSTEM STATISTICS")
    print(f"  Total books        : {stats['total_books']}")
    print(f"  Total users        : {stats['total_users']}")
    print(f"  Current loans      : {stats['active_loans']}")
    print(f"  Current reservations: {stats['reservations']}")
    print(f"\n  Books with insufficient stock (fewer than 3 copies):")
    print_table(stats["low_stock"], [("BookId", "Book ID"), ("BookName", "Title"), ("Stock", "Stock")])
    print("\n  Circulation frequency (most borrowed first):")
    print_table(stats["frequency"], [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Times circulated")])
    if confirm("Generate statistical charts now (saved to data/charts)?"):
        paths = chart_generator.generate_all_charts()
        if paths:
            for path in paths:
                print(f"  Chart saved: {path}")
        else:
            print("  [X] No chart could be generated (no data or a file error). See logs/system.log.")
    pause()


def run_admin_menu():
    if not _require_admin():
        return
    run_menu(
        f"ADMIN MENU - {auth_service.current_user['Name']} ({_admin_id()})",
        [
            ("u", "User management", run_user_management),
            ("k", "Book management", run_book_menu),
            ("c", "Circulation management", circulation_management_action),
            ("s", "System statistics and charts", statistics_action),
            ("d", "Data export/import and backup", run_data_menu),
            ("r", "Regular user functions", lambda: run_user_menu(include_logout=False)),
        ],
        back_label="Logout",
    )
