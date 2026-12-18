"""Administrator tools for user accounts: CRUD and permission (role) settings."""
from cli.console import ask, confirm, pause, print_header, print_table
from cli.menu import Menu, MenuItem
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                ("Tel", "Contact"), ("Created", "Created")]


def _validate_role(value: str):
    if value in ("0", "1"):
        return True, ""
    return False, "Enter 0 for regular user or 1 for administrator."


def _report(ok: bool, message: str) -> None:
    print(("SUCCESS: " if ok else "FAILED: ") + message)
    pause()


class UserManagementMenu:
    def __init__(self) -> None:
        self.menu = Menu(
            "USER MANAGEMENT",
            [
                MenuItem("1", "List all users", self._list, "l"),
                MenuItem("2", "Add a user", self._add, "a"),
                MenuItem("3", "View user details", self._view, "v"),
                MenuItem("4", "Update user information", self._update, "u"),
                MenuItem("5", "Delete a user", self._delete, "d"),
                MenuItem("6", "Change user role (permission)", self._change_role, "p"),
            ],
            help_topic="user_mgmt",
            admin_only=True,
        )

    def run(self) -> None:
        self.menu.run()

    def _list(self) -> None:
        rows = [{
            "StudentId": u.student_id,
            "Name": u.name,
            "Role": "Administrator" if u.is_administrator else "Regular",
            "Tel": u.tel or "",
            "Created": u.create_time or "",
        } for u in user_service.get_all_users()]
        print_header("ALL USERS")
        print_table(rows, USER_COLUMNS)
        pause()

    def _add(self) -> None:
        print_header("ADD A USER")
        student_id = ask("Student ID", validator.validate_student_id)
        if student_id is None:
            return
        name = ask("Name", validator.validate_name)
        if name is None:
            return
        password = ask("Initial password (6-20 characters)", validator.validate_password, secret=True)
        if password is None:
            return
        tel = ask("Contact", validator.validate_tel, optional=True)
        if tel is None:
            return
        role = ask("Role (0 = regular user, 1 = administrator)", _validate_role)
        if role is None:
            return
        ok, message = user_service.create_user(student_id, name, password, tel or None, int(role))
        _report(ok, message)

    def _view(self) -> None:
        print_header("USER DETAILS")
        student_id = ask("Student ID", validator.validate_student_id)
        if student_id is None:
            return
        user = user_service.get_user_by_id(student_id)
        if user is None:
            print("User not found.")
        else:
            print(f"  Student ID : {user.student_id}")
            print(f"  Name       : {user.name}")
            print(f"  Role       : {'Administrator' if user.is_administrator else 'Regular user'}")
            print(f"  Contact    : {user.tel or '-'}")
            print(f"  Created    : {user.create_time or '-'}")
            print(f"  Updated    : {user.update_time or '-'}")
        pause()

    def _update(self) -> None:
        print_header("UPDATE USER")
        student_id = ask("Student ID to update", validator.validate_student_id)
        if student_id is None:
            return
        user = user_service.get_user_by_id(student_id)
        if user is None:
            _report(False, "User not found.")
            return
        print(f"Current name: {user.name}, contact: {user.tel or '-'}. Enter to keep a value.")
        name = ask("New name", validator.validate_name, optional=True)
        if name is None:
            return
        tel = ask("New contact", validator.validate_tel, optional=True)
        if tel is None:
            return
        password = ask("New password", validator.validate_password, optional=True, secret=True)
        if password is None:
            return
        if not (name or tel or password):
            print("No changes were entered.")
            pause()
            return
        ok, message = user_service.update_user(
            student_id,
            name=name or None,
            password=password or None,
            tel=tel or None,
        )
        _report(ok, message)

    def _delete(self) -> None:
        print_header("DELETE USER")
        student_id = ask("Student ID to delete", validator.validate_student_id)
        if student_id is None:
            return
        if student_id == auth_service.current_student_id():
            _report(False, "You cannot delete the account you are logged in with.")
            return
        if user_service.get_user_by_id(student_id) is None:
            _report(False, "User not found.")
            return
        if not confirm(f"Permanently delete user '{student_id}' and their circulation history?"):
            print("Deletion cancelled.")
            pause()
            return
        ok, message = user_service.delete_user(student_id)
        _report(ok, message)

    def _change_role(self) -> None:
        print_header("CHANGE USER ROLE")
        student_id = ask("Student ID", validator.validate_student_id)
        if student_id is None:
            return
        role = ask("New role (0 = regular user, 1 = administrator)", _validate_role)
        if role is None:
            return
        if student_id == auth_service.current_student_id() and role == "0":
            _report(False, "You cannot remove your own administrator rights while logged in.")
            return
        if not confirm(f"Change role of '{student_id}'?"):
            print("Change cancelled.")
            pause()
            return
        ok, message = user_service.set_admin_role(student_id, role == "1")
        _report(ok, message)
