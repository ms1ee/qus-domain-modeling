"""Administrator menu and user account management."""
from cli import admin_tools, book_menu, user_menu
from cli.io_utils import ask, ask_new_password, ask_update, confirm, ensure_admin, print_table, prompt
from cli.menu import Menu, MenuItem
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID", 14), ("Name", "Name", 16), ("Role", "Role", 8),
    ("tel", "Contact", 20), ("CreateTime", "Created", 19),
]


def _format_users(users):
    rows = []
    for user in users:
        row = dict(user)
        row["Role"] = "Admin" if int(user["IsAdmin"]) == 1 else "User"
        rows.append(row)
    return rows


def add_user_action():
    if not ensure_admin():
        return
    sid = ask("Student ID", validator.validate_student_id)
    name = ask("Name", validator.validate_name)
    password = ask_new_password()
    tel = ask("Contact (optional)", validator.validate_contact, optional=True)
    make_admin = prompt("Grant administrator role? (y/N): ").lower() in ("y", "yes")
    ok, message = user_service.register_user(sid, name, password, tel or None)
    if ok and make_admin:
        _, role_message = user_service.set_user_role(sid, True)
        message = f"{message} {role_message}"
    print(message)


def list_users_action():
    if not ensure_admin():
        return
    print_table(_format_users(user_service.get_all_users()), USER_COLUMNS)


def view_user_action():
    if not ensure_admin():
        return
    sid = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print(f"User '{sid}' was not found.")
        return
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {'Administrator' if int(user['IsAdmin']) == 1 else 'Regular user'}")
    print(f"  Contact    : {user['tel'] or '-'}")
    print(f"  Created    : {user['CreateTime']}")
    print(f"  Updated    : {user['UpdateTime']}")
    circulation = borrow_service.get_user_circulation(sid)
    print(f"  Books on loan: {len(circulation['current'])}")
    print(f"  Reservations : {len(circulation['reservations'])}")


def update_user_action():
    if not ensure_admin():
        return
    sid = ask("Student ID to update", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        print(f"User '{sid}' was not found.")
        return
    print("Press Enter to keep a value.")
    name = ask_update("New name", validator.validate_name, allow_clear=False)
    password = ask_update("New password", validator.validate_password, allow_clear=False)
    tel = ask_update("New contact", validator.validate_contact)
    _, message = user_service.update_user(sid, name=name, password=password, tel=tel)
    print(message)


def delete_user_action():
    if not ensure_admin():
        return
    sid = ask("Student ID to delete", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        print(f"User '{sid}' was not found.")
        return
    if not confirm(f"Delete user '{sid}' and their circulation history?"):
        print("Deletion cancelled.")
        return
    _, message = user_service.delete_user(sid)
    print(message)


def change_role_action():
    if not ensure_admin():
        return
    sid = ask("Student ID", validator.validate_student_id)
    role = ask("New role (a = administrator, u = regular user)")
    if role.lower() not in ("a", "u"):
        print("Invalid role. Enter 'a' or 'u'.")
        return
    _, message = user_service.set_user_role(sid, role.lower() == "a")
    print(message)


def run_user_management():
    if not ensure_admin():
        return
    items = [
        MenuItem("a", "Add user", add_user_action),
        MenuItem("l", "List all users", list_users_action),
        MenuItem("v", "View user details", view_user_action),
        MenuItem("e", "Update user information", update_user_action),
        MenuItem("x", "Delete user", delete_user_action),
        MenuItem("p", "Change user role (permission)", change_role_action),
    ]
    Menu("User Management", items).run()


def run_admin_menu():
    if not ensure_admin():
        return
    name = auth_service.current_user["Name"]
    items = [
        MenuItem("u", "User management", run_user_management),
        MenuItem("g", "Book management", book_menu.run_book_menu),
        MenuItem("c", "Circulation management", admin_tools.run_circulation_menu),
        MenuItem("y", "System statistics", admin_tools.run_statistics_menu),
        MenuItem("d", "Data import / export", admin_tools.run_data_menu),
        MenuItem("p", "Backup and recovery", admin_tools.run_backup_menu),
        MenuItem("r", "Regular user functions", user_menu.run_user_menu),
    ]
    Menu(f"Administrator Menu - {name}", items, back_label="Logout").run()
