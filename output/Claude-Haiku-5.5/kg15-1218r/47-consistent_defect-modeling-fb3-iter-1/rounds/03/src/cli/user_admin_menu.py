"""Level-2 menu: administrator user account management."""
from cli.common import ask, ask_valid, confirm, pause, print_result, print_rows, print_title, require_role
from cli.forms import ask_new_password
from cli.menu import Menu, MenuOption
from services.user_service import user_service
from services.borrow_service import borrow_service
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID", 16),
    ("Name", "Name", 20),
    ("Role", "Role", 14),
    ("tel", "Contact", 22),
    ("CreateTime", "Created", 19),
]


class UserManagementMenu:
    """Create, read, update, delete user accounts and change roles."""

    def run(self) -> None:
        if not require_role(admin=True):
            return
        Menu("USER MANAGEMENT", [
            MenuOption("List all users", self.list_users, "l"),
            MenuOption("Register new user", self.add_user, "a"),
            MenuOption("View user details", self.view_user, "v"),
            MenuOption("Update user information", self.update_user, "u"),
            MenuOption("Delete user", self.delete_user, "d"),
            MenuOption("Change user role (admin/regular)", self.change_role, "r"),
        ]).run()

    def list_users(self) -> None:
        rows = [{
            "StudentId": u.student_id,
            "Name": u.name,
            "Role": u.role,
            "tel": u.tel or "",
            "CreateTime": u.create_time or "",
        } for u in user_service.get_all_users()]
        print_title("ALL USERS")
        print_rows(rows, USER_COLUMNS)
        pause()

    def add_user(self) -> None:
        print_title("REGISTER NEW USER")
        sid = ask_valid("Student ID: ", validator.validate_student_id)
        name = ask_valid("Name: ", validator.validate_name)
        password = ask_new_password()
        tel = ask_valid("Contact (optional): ", validator.validate_contact, optional=True)
        ok, message = user_service.register_user(sid, name, password, tel or None)
        print_result(ok, message)
        pause()

    def _pick_user(self):
        sid = ask_valid("Student ID: ", validator.validate_student_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_result(False, f"No user with student ID {sid}.")
            pause()
        return user

    def view_user(self) -> None:
        user = self._pick_user()
        if user is None:
            return
        history = borrow_service.get_user_history(user.student_id)
        print_title("USER DETAILS")
        print(f"  Student ID   : {user.student_id}")
        print(f"  Name         : {user.name}")
        print(f"  Role         : {user.role}")
        print(f"  Contact      : {user.tel or '-'}")
        print(f"  Created      : {user.create_time or '-'}")
        print(f"  Current loans: {len(history['current'])}")
        print(f"  Reservations : {len(history['reservations'])}")
        pause()

    def update_user(self) -> None:
        user = self._pick_user()
        if user is None:
            return
        print("Press Enter to keep the current value.")
        name = ask_valid(f"New name [{user.name}]: ", validator.validate_name, optional=True)
        change_password = ask("Change password? [y/N]: ").lower() in ("y", "yes")
        password = ask_new_password() if change_password else None
        tel_input = ask_valid(f"New contact [{user.tel or '-'}] ('-' clears): ",
                              validator.validate_contact, optional=True)
        tel = None
        if tel_input == "-":
            tel = ""
        elif tel_input:
            tel = tel_input
        ok, message = user_service.update_user(user.student_id, name=name or None,
                                               password=password, tel=tel)
        print_result(ok, message)
        pause()

    def delete_user(self) -> None:
        user = self._pick_user()
        if user is None:
            return
        if not confirm(f"Delete user {user.student_id} ({user.name})? Their history will be removed"):
            print("Deletion cancelled.")
            pause()
            return
        ok, message = user_service.delete_user(user.student_id)
        print_result(ok, message)
        pause()

    def change_role(self) -> None:
        user = self._pick_user()
        if user is None:
            return
        print(f"Current role of {user.student_id}: {user.role}")
        print("  [1] Administrator")
        print("  [2] Regular user")
        choice = ask("Select new role: ")
        if choice not in ("1", "2"):
            print("[Input error] Invalid choice.")
            pause()
            return
        ok, message = user_service.set_role(user.student_id, choice == "1")
        print_result(ok, message)
        pause()
