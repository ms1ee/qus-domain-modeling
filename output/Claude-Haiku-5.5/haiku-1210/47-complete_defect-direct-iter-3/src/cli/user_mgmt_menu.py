"""Administrator user management: list, register, view, update, delete and role changes."""
from cli.console import ask_password, ask_password_confirm, ask_text, choose, confirm, pause, print_section, \
    print_table, show_result
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("Role", "Role"),
    ("tel", "Contact"),
    ("CreateTime", "Created"),
]


def _with_role(users):
    return [dict(user, Role="Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user")
            for user in users]


def run_user_management_menu():
    while auth_service.require_admin():
        choice = choose(
            "USER MANAGEMENT",
            [
                ("l", "List all users", "list"),
                ("a", "Register a new user", "add"),
                ("v", "View user details", "view"),
                ("u", "Update user information", "update"),
                ("d", "Delete a user", "delete"),
                ("r", "Change user role", "role"),
            ],
        )
        if choice is None:
            return
        if choice == "list":
            print_table(_with_role(user_service.get_all_users()), USER_COLUMNS)
            pause()
        elif choice == "add":
            add_user_flow()
        elif choice == "view":
            view_user_flow()
        elif choice == "update":
            update_user_flow()
        elif choice == "delete":
            delete_user_flow()
        elif choice == "role":
            role_flow()


def add_user_flow():
    print_section("Register a new user")
    student_id = ask_text("Student ID", validate=validator.validate_student_id)
    if student_id is None:
        return
    name = ask_text("Name (1-20 characters)", validate=validator.validate_name)
    if name is None:
        return
    password = ask_password_confirm("Password", validator.validate_password)
    if password is None:
        print("Registration cancelled.")
        return
    tel = ask_text("Contact (optional)", validate=validator.validate_contact, required=False)
    if tel is None:
        return
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    show_result(ok, message)
    if ok and confirm("Grant administrator rights to this user?"):
        ok, message = user_service.set_user_role(student_id, True)
        show_result(ok, message)


def view_user_flow():
    student_id = ask_text("Student ID", validate=validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    print_section("User details")
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {'Administrator' if int(user['IsAdmin'] or 0) == 1 else 'Regular user'}")
    print(f"  Contact    : {user['tel'] or '-'}")
    print(f"  Created    : {user['CreateTime']}")
    print(f"  Updated    : {user['UpdateTime']}")
    pause()


def update_user_flow():
    student_id = ask_text("Student ID of the user to update", validate=validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    print("Leave a field blank to keep its current value.")
    name = ask_text(f"Name [{user['Name']}]", validate=validator.validate_name, required=False)
    if name is None:
        return
    new_password = ask_password("New password (blank to keep)")
    tel = ask_text(f"Contact [{user['tel'] or '-'}]", validate=validator.validate_contact, required=False)
    if tel is None:
        return
    ok, message = user_service.update_user(
        student_id,
        name=name or None,
        password=new_password or None,
        tel=tel or None,
    )
    show_result(ok, message)


def delete_user_flow():
    student_id = ask_text("Student ID of the user to delete", validate=validator.validate_student_id)
    if student_id is None:
        return
    current = auth_service.current_user
    if current and current["StudentId"] == student_id:
        show_result(False, "You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    print(f"You are about to delete user {user['StudentId']} ({user['Name']}).")
    print("Their circulation history will also be removed. This cannot be undone.")
    if not confirm("Confirm deletion?"):
        show_result(False, "Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    show_result(ok, message)


def role_flow():
    student_id = ask_text("Student ID", validate=validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, "User not found.")
        return
    currently_admin = int(user["IsAdmin"] or 0) == 1
    question = "Revoke administrator rights from this user?" if currently_admin \
        else "Grant administrator rights to this user?"
    if not confirm(question):
        show_result(False, "Role change cancelled.")
        return
    ok, message = user_service.set_user_role(student_id, not currently_admin)
    show_result(ok, message)
