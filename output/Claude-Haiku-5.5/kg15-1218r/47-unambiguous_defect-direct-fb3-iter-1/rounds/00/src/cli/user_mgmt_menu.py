"""Administrator user management: list, view, update, permissions and deletion."""

from cli.actions import register_flow
from cli.console import ask, ask_password, confirm, pause, print_banner, print_table
from cli.menu import MenuItem, MenuScreen
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def _operator():
    return auth_service.current_student_id()


def _role(user):
    return "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"


def list_users_flow():
    print_banner("All Users")
    users = user_service.get_all_users()
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [[u["StudentId"], u["Name"], _role(u), u["tel"], u["CreateTime"]] for u in users],
    )
    pause()


def _ask_existing_user():
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return None, None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        pause()
        return None, None
    return sid, user


def view_user_flow():
    print_banner("User Details")
    sid, user = _ask_existing_user()
    if user is None:
        return
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {_role(user)}")
    print(f"  Contact    : {user['tel'] or '-'}")
    print(f"  Created    : {user['CreateTime']}")
    print(f"  Updated    : {user['UpdateTime']}")
    pause()


def update_user_flow():
    print_banner("Update User")
    sid, user = _ask_existing_user()
    if user is None:
        return
    print("  Press Enter to keep the current value. Type '-' to clear the contact.")
    name = ask(f"Name [{user['Name']}]", validator.validate_name, optional=True)
    if name is None:
        return
    tel = ask(f"Contact [{user['tel'] or '-'}]", validator.validate_contact, optional=True)
    if tel is None:
        return
    password = ask_password("New password (leave blank to keep)", validator.validate_password, optional=True)
    if password is None:
        return
    if tel == "-":
        tel = ""
    elif tel == "":
        tel = None
    ok, msg = user_service.update_user(
        sid,
        name=name or None,
        tel=tel,
        password=password or None,
    )
    print(f"  [{'SUCCESS' if ok else 'FAILED'}] {msg}")
    pause()


def change_permission_flow():
    print_banner("Change User Permission")
    sid, user = _ask_existing_user()
    if user is None:
        return
    print(f"  Current role: {_role(user)}")
    choice = ask(
        "New role (1 = Administrator, 2 = Regular user)",
        lambda v: (v in ("1", "2"), "Enter 1 or 2."),
    )
    if choice is None:
        return
    make_admin = choice == "1"
    if not confirm(f"Change the role of {sid} to {'Administrator' if make_admin else 'Regular user'}?"):
        print("  Change cancelled.")
        pause()
        return
    ok, msg = user_service.set_permission(sid, make_admin, _operator())
    print(f"  [{'SUCCESS' if ok else 'FAILED'}] {msg}")
    pause()


def delete_user_flow():
    print_banner("Delete User")
    sid, user = _ask_existing_user()
    if user is None:
        return
    if not confirm(f"Are you sure you want to permanently delete user {sid} ({user['Name']})?"):
        print("  Deletion cancelled.")
        pause()
        return
    ok, msg = user_service.delete_user(sid, _operator())
    print(f"  [{'SUCCESS' if ok else 'FAILED'}] {msg}")
    pause()


class UserManagementMenu(MenuScreen):
    """User management menu for administrators."""

    title = "User Management"

    def build_items(self):
        return [
            MenuItem("1", "l", "List all users", list_users_flow),
            MenuItem("2", "v", "View user details", view_user_flow),
            MenuItem("3", "r", "Register new user", register_flow),
            MenuItem("4", "u", "Update user information", update_user_flow),
            MenuItem("5", "p", "Change user permission", change_permission_flow),
            MenuItem("6", "d", "Delete user", delete_user_flow),
        ]
