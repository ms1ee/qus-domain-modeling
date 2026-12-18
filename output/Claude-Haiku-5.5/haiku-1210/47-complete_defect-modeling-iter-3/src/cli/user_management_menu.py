"""User management (administrator only)."""
from cli.console import MenuItem, ask_valid, confirm, print_error, print_info, print_result, print_table, print_title, run_menu
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def _require_admin():
    if not auth_service.require_admin():
        print_error("Administrator privileges are required.")
        return False
    return True


def _ask_existing_user(label="Student ID"):
    sid = ask_valid(label, validator.validate_student_id)
    if sid is None:
        return None, None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error(f"User {sid} was not found.")
        return None, None
    return sid, user


def list_users_flow():
    if not _require_admin():
        return
    print_title("All Users")
    users = user_service.get_all_users()
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [[u.student_id, u.name, "Administrator" if u.is_administrator else "Regular",
          u.tel or "-", u.create_time or "-"] for u in users],
    )
    print(f"  Total: {len(users)} user(s)")


def add_user_flow():
    if not _require_admin():
        return
    print_title("Add a User")
    print_info("Type /cancel at any prompt to abort.")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        return
    password = input("Initial password: ")
    ok, err = validator.validate_password(password)
    if not ok:
        print_error(err)
        return
    tel = ask_valid("Contact (optional)", validator.validate_contact, required=False)
    if tel is None:
        return
    role = input("Role (0 = regular user, 1 = administrator) [0]: ").strip() or "0"
    if role not in ("0", "1"):
        print_error("Role must be 0 or 1.")
        return
    ok, message = user_service.create_user(sid, name, password, tel or None,
                                           is_admin=role == "1", operator=auth_service.operator_id())
    print_result(ok, message)


def update_user_flow():
    if not _require_admin():
        return
    print_title("Update a User")
    print_info("Press Enter to keep the current value. Type /cancel to abort.")
    sid, user = _ask_existing_user("Student ID to update")
    if user is None:
        return
    name = ask_valid(f"New name [{user.name}]", validator.validate_name, required=False)
    if name is None:
        return
    tel = ask_valid(f"New contact [{user.tel or '-'}]", validator.validate_contact, required=False)
    if tel is None:
        return
    password = input("New password (leave blank to keep): ")
    if password and not validator.validate_password(password)[0]:
        print_error(validator.validate_password(password)[1])
        return
    if not name and not tel and not password:
        print_info("No changes were entered.")
        return
    ok, message = user_service.update_user(
        sid,
        name=name or None,
        tel=tel or None if tel else None,
        password=password or None,
    )
    print_result(ok, message)


def delete_user_flow():
    if not _require_admin():
        return
    print_title("Delete a User")
    sid, user = _ask_existing_user("Student ID to delete")
    if user is None:
        return
    if sid == auth_service.operator_id():
        print_error("You cannot delete the account you are currently logged in with.")
        return
    print_info(f"User: {user.name} ({sid}), role: {'Administrator' if user.is_administrator else 'Regular'}")
    if not confirm(f"Are you sure you want to permanently delete user {sid}?"):
        print_info("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid, operator=auth_service.operator_id())
    print_result(ok, message)


def set_privilege_flow():
    if not _require_admin():
        return
    print_title("Change User Privilege Level")
    sid, user = _ask_existing_user()
    if user is None:
        return
    if sid == auth_service.operator_id() and user.is_administrator:
        print_error("You cannot revoke your own administrator rights.")
        return
    print_info(f"Current role of {sid}: {'Administrator' if user.is_administrator else 'Regular user'}")
    role = input("New role (0 = regular user, 1 = administrator): ").strip()
    if role not in ("0", "1"):
        print_error("Role must be 0 or 1.")
        return
    if not confirm(f"Set the role of {sid} to {'Administrator' if role == '1' else 'Regular user'}?"):
        print_info("Change cancelled.")
        return
    ok, message = user_service.set_user_privilege(sid, role == "1", operator=auth_service.operator_id())
    print_result(ok, message)


def show_user_management_menu():
    if not _require_admin():
        return
    items = [
        MenuItem("1", "l", "List all users", list_users_flow),
        MenuItem("2", "a", "Add a user", add_user_flow),
        MenuItem("3", "u", "Update user information", update_user_flow),
        MenuItem("4", "d", "Delete a user", delete_user_flow),
        MenuItem("5", "p", "Change privilege level", set_privilege_flow),
    ]
    run_menu("User Management", items, back_label="Return to administrator menu")
