"""User management for administrators, plus the shared new-account registration flow."""
from services.auth_service import auth_service
from services.user_service import user_service
from ui.console import ask, ask_password, choose, confirm, press_enter, print_table, read_password, run_action
from utils.validators import validator

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("IsAdmin", "Admin (1=yes)"),
                ("tel", "Contact"), ("CreateTime", "Created")]


def register_new_user_flow():
    """Register a regular user account. Used by the main menu and by administrators."""
    sid = ask("Student ID (letters/digits, max 20)", validator.validate_student_id)
    if sid is None:
        return
    name = ask("Name", validator.validate_name)
    if name is None:
        return
    password = ask_password("Password (6-40 characters)")
    tel = ask("Contact (phone/e-mail, optional)", validator.validate_tel, optional=True)
    if tel is None:
        return
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    print(f"  {msg}")


def _view_user():
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    print(f"\n  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Admin      : {'Yes' if int(user['IsAdmin'] or 0) == 1 else 'No'}")
    print(f"  Contact    : {user['tel'] or '-'}")
    print(f"  Created    : {user['CreateTime']}")
    press_enter()


def _update_user():
    sid = ask("Student ID to update", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is None:
        print("  User not found.")
        return
    name = ask("New name (blank = keep)", validator.validate_name, optional=True)
    if name is None:
        return
    tel = ask("New contact (blank = keep)", validator.validate_tel, optional=True)
    if tel is None:
        return
    password = None
    if confirm("Change the password of this user?"):
        password = ask_password("New password")
    ok, msg = user_service.update_user(sid, name=name or None, tel=tel or None, password=password)
    print(f"  {msg}")


def _change_permission():
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is None:
        print("  User not found.")
        return
    if sid == auth_service.current_user["StudentId"]:
        print("  You cannot change your own permission level.")
        return
    answer = ask("Grant administrator rights? (y/n)",
                 lambda v: (v.lower() in ("y", "n"), "Enter y or n."))
    if answer is None:
        return
    ok, msg = user_service.set_user_role(sid, answer.lower() == "y")
    print(f"  {msg}")


def _delete_user():
    sid = ask("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    if sid == auth_service.current_user["StudentId"]:
        print("  You cannot delete the account you are logged in with.")
        return
    if not confirm(f"Delete user {sid} ({user['Name']})?"):
        print("  Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    print(f"  {msg}")


def run_user_management():
    while True:
        choice = choose("USER MANAGEMENT", [
            ("1", "l", "List all users"),
            ("2", "v", "View user details"),
            ("3", "r", "Register new user"),
            ("4", "u", "Update user information"),
            ("5", "p", "Change user permission"),
            ("6", "d", "Delete user"),
            ("0", "b", "Back to previous menu"),
        ])
        if choice == "0":
            return
        if not auth_service.is_admin():
            print("  Permission denied: administrator rights required.")
            return
        if choice == "1":
            print_table(user_service.get_all_users(), USER_COLUMNS)
            press_enter()
        elif choice == "2":
            run_action(_view_user)
        elif choice == "3":
            run_action(register_new_user_flow)
        elif choice == "4":
            run_action(_update_user)
        elif choice == "5":
            run_action(_change_permission)
        elif choice == "6":
            run_action(_delete_user)
