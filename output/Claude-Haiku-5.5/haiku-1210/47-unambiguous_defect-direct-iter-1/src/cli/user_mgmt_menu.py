"""User management menu for administrators and the shared registration flow."""
from cli.console import (
    Menu, confirm, pause, print_header, print_table, prompt_new_password, prompt_update, prompt_valid,
    require_admin,
)
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                ("tel", "Contact"), ("CreateTime", "Created")]


def register_new_user():
    """Collect registration details interactively. Returns (bool success, str message)."""
    sid = prompt_valid("Student ID (4-10 letters/digits): ", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is not None:
        return False, f"Student ID {sid} is already registered."
    name = prompt_valid("Name (1-20 characters): ", validator.validate_name)
    password = prompt_new_password()
    tel = prompt_valid("Contact phone/email (optional, Enter to skip): ", validator.validate_tel, optional=True)
    return user_service.register_user(sid, name, password, tel)


class UserManagementMenu:
    def __init__(self):
        self.menu = Menu("User Management", [
            ("List all users", self.list_users, "L"),
            ("View user details", self.view_user, "V"),
            ("Register new user", self.register_user, "R"),
            ("Update user information", self.update_user, "U"),
            ("Change user permission level", self.change_permission, "P"),
            ("Delete user", self.delete_user, "D"),
        ], help_text="  Permission level: Administrator or Regular user. Deletion requires confirmation.")

    def run(self):
        if not require_admin():
            return
        self.menu.run()

    @staticmethod
    def _load(prompt):
        sid = prompt_valid(prompt, validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            print("  User not found.")
            return None
        return user

    def list_users(self):
        print_header("All Users")
        rows = []
        for user in user_service.get_all_users():
            row = dict(user)
            row["Role"] = "Administrator" if user.get("IsAdmin") == 1 else "Regular user"
            rows.append(row)
        print_table(rows, USER_COLUMNS)
        pause()

    def view_user(self):
        print_header("User Details")
        user = self._load("Student ID: ")
        if user is not None:
            role = "Administrator" if user.get("IsAdmin") == 1 else "Regular user"
            print(f"  Student ID : {user['StudentId']}")
            print(f"  Name       : {user['Name']}")
            print(f"  Role       : {role}")
            print(f"  Contact    : {user.get('tel') or '-'}")
            print(f"  Created    : {user.get('CreateTime')}")
            print(f"  Updated    : {user.get('UpdateTime')}")
        pause()

    def register_user(self):
        print_header("Register New User")
        ok, message = register_new_user()
        print(f"  {message}")
        pause()

    def update_user(self):
        print_header("Update User")
        user = self._load("Student ID to update: ")
        if user is None:
            pause()
            return
        name = prompt_update("Name", user["Name"], validator.validate_name, allow_clear=False)
        password = prompt_new_password() if confirm("Change this user's password?") else None
        tel = prompt_update("Contact", user.get("tel"), validator.validate_tel)
        ok, message = user_service.update_user(user["StudentId"], name=name, password=password, tel=tel)
        print(f"  {message}")
        pause()

    def change_permission(self):
        print_header("Change Permission Level")
        user = self._load("Student ID: ")
        if user is None:
            pause()
            return
        make_admin = user.get("IsAdmin") != 1
        action = "grant administrator rights to" if make_admin else "revoke administrator rights from"
        if not confirm(f"Do you want to {action} {user['StudentId']} ({user['Name']})?"):
            print("  Permission change cancelled.")
            pause()
            return
        ok, message = user_service.set_admin_flag(user["StudentId"], make_admin)
        print(f"  {message}")
        pause()

    def delete_user(self):
        print_header("Delete User")
        user = self._load("Student ID to delete: ")
        if user is None:
            pause()
            return
        if not confirm(f"Permanently delete user {user['StudentId']} ({user['Name']})? This cannot be undone"):
            print("  Deletion cancelled.")
            pause()
            return
        ok, message = user_service.delete_user(user["StudentId"])
        print(f"  {message}")
        pause()
