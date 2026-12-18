"""Administrator user management: list, view, create, update, role change and deletion."""
from cli.console import (Menu, MenuItem, ask, ask_password, confirm, print_error, print_header,
                         print_info, print_table, prompt, show_result)
from cli.permissions import require_admin
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


def _role(user):
    return "Administrator" if user["IsAdmin"] else "Regular"


class UserAdminMenu:
    def __init__(self):
        self.menu = Menu("User Management", [
            MenuItem("1", "l", "List all users", self.list_users),
            MenuItem("2", "v", "View user details", self.view_user),
            MenuItem("3", "a", "Register a new user", self.add_user),
            MenuItem("4", "u", "Update user information", self.update_user),
            MenuItem("5", "p", "Change user permission (role)", self.change_role),
            MenuItem("6", "d", "Delete a user", self.delete_user),
            MenuItem("0", "q", "Back to administrator menu", None),
        ])

    def run(self):
        if not require_admin():
            return
        self.menu.run()

    @staticmethod
    def _current_id():
        user = auth_service.current_user
        return user["StudentId"] if user else None

    def list_users(self):
        users = user_service.get_all_users()
        print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                    [[u["StudentId"], u["Name"], _role(u), u["tel"], u["CreateTime"]] for u in users])
        print_info(f"{len(users)} user(s) registered.")
        return None

    def view_user(self):
        sid = ask("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return None
        print(f"  Student ID : {user['StudentId']}\n  Name       : {user['Name']}\n"
              f"  Role       : {_role(user)}\n  Contact    : {user['tel'] or '-'}\n"
              f"  Created    : {user['CreateTime']}")
        records = borrow_service.get_user_records(sid)
        print_info(f"Borrowed: {len(records['borrowed'])}, reserved: {len(records['reserved'])}, "
                   f"returned: {len(records['history'])}")
        return None

    def add_user(self):
        print_header("Register a New User")
        sid = ask("Student ID (1-20 letters/digits)", validator.validate_student_id)
        if sid is None:
            return None
        name = ask("Name", validator.validate_name)
        if name is None:
            return None
        password = ask_password("Initial password (6-32 characters)", validator.validate_password)
        if password is None:
            return None
        tel = ask("Contact phone/email (optional)", validator.validate_tel, optional=True)
        if tel is None:
            return None
        show_result(user_service.register_user(sid, name, password, tel or None))
        return None

    def update_user(self):
        sid = ask("Student ID to update", validator.validate_student_id)
        if sid is None:
            return None
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return None
        print("  [1] Name  [2] Contact  [3] Password  [0] Cancel")
        choice = prompt("Choose the field to update: ")
        if choice in ("", "0"):
            return None
        if choice == "1":
            value = ask("New name", validator.validate_name)
            if value is None:
                return None
            show_result(user_service.update_user(sid, name=value))
        elif choice == "2":
            value = ask("New contact (blank to clear)", validator.validate_tel, optional=True)
            if value is None:
                return None
            show_result(user_service.update_user(sid, tel=value))
        elif choice == "3":
            value = ask_password("New password (6-32 characters)", validator.validate_password)
            if value is None:
                return None
            show_result(user_service.update_user(sid, password=value))
        else:
            print_error("Invalid field selection.")
        return None

    def change_role(self):
        sid = ask("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        if sid == self._current_id():
            print_error("You cannot change your own role while logged in.")
            return None
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return None
        print(f"Current role of {sid}: {_role(user)}")
        print("  [1] Administrator  [2] Regular user  [0] Cancel")
        choice = prompt("Select the new role: ")
        if choice not in ("1", "2"):
            print_info("Permission change cancelled.")
            return None
        show_result(user_service.set_admin_flag(sid, choice == "1"))
        return None

    def delete_user(self):
        sid = ask("Student ID to delete", validator.validate_student_id)
        if sid is None:
            return None
        if sid == self._current_id():
            print_error("You cannot delete your own account while logged in.")
            return None
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_error("User not found.")
            return None
        print(f"  Student ID: {user['StudentId']}  Name: {user['Name']}  Role: {_role(user)}")
        if not confirm("Permanently delete this user and their history?"):
            print_info("Deletion cancelled.")
            return None
        show_result(user_service.delete_user(sid))
        return None
