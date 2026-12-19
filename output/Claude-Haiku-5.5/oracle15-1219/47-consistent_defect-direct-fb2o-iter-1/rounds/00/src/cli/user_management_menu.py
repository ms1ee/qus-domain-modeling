"""Administrator user management: list, view, add, update, change role and delete users."""
from cli.display import print_user_detail, print_user_table
from cli.menu_utils import Menu, MenuItem, ask_valid, confirm, pause, print_result, print_title, prompt
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def _admin_guard():
    if not auth_service.is_admin():
        print_result(False, "Access denied: administrator privileges required.")
        return False
    return True


class UserManagementMenu:
    def __init__(self):
        self.menu = Menu("USER MANAGEMENT", [
            MenuItem("1", "l", "List all users", self.list_users),
            MenuItem("2", "v", "View user details", self.view_user),
            MenuItem("3", "a", "Add a user", self.add_user),
            MenuItem("4", "u", "Update user information", self.update_user),
            MenuItem("5", "r", "Change user role (admin/regular)", self.change_role),
            MenuItem("6", "d", "Delete a user", self.delete_user),
            MenuItem("0", "b", "Back", None, back=True),
        ])

    def run(self):
        if _admin_guard():
            self.menu.run()

    def list_users(self):
        print_title("ALL USERS")
        print_user_table(user_service.get_all_users())
        pause()

    def _ask_sid(self):
        return ask_valid("Student ID", validator.validate_student_id)

    def view_user(self):
        print_title("VIEW USER")
        sid = self._ask_sid()
        if sid is not None:
            user = user_service.get_user_by_id(sid)
            if user is None:
                print_result(False, "User not found.")
            else:
                print_user_detail(user)
        pause()

    def add_user(self):
        print_title("ADD A USER")
        sid = self._ask_sid()
        if sid is None:
            print("Cancelled.")
            pause()
            return
        name = ask_valid("Name", validator.validate_name)
        password = ask_valid("Password (6-40 characters)", validator.validate_password)
        contact = ask_valid("Contact", validator.validate_contact, optional=True)
        if name is None or password is None or contact is None:
            print("Cancelled.")
            pause()
            return
        make_admin = confirm("Grant administrator privileges to this user?")
        ok, msg = user_service.register_user(sid, name, password, tel=contact or None)
        if ok and make_admin:
            ok2, msg2 = user_service.set_user_role(sid, True)
            msg += " " + msg2 if ok2 else " (Role change failed: " + msg2 + ")"
        print_result(ok, msg)
        pause()

    def update_user(self):
        print_title("UPDATE USER")
        sid = self._ask_sid()
        if sid is None:
            print("Cancelled.")
            pause()
            return
        user = user_service.get_user_by_id(sid)
        if user is None:
            print_result(False, "User not found.")
            pause()
            return
        print("Press Enter to keep the current value.")
        name = ask_valid(f"New name [{user['Name']}]", validator.validate_name, optional=True)
        password = ask_valid("New password", validator.validate_password, optional=True)
        contact = ask_valid("New contact", validator.validate_contact, optional=True)
        if name is None or password is None or contact is None:
            print("Cancelled.")
            pause()
            return
        ok, msg = user_service.update_user(sid, name=name or None, password=password or None,
                                           tel=contact or None)
        print_result(ok, msg)
        pause()

    def change_role(self):
        print_title("CHANGE USER ROLE")
        sid = self._ask_sid()
        if sid is None:
            print("Cancelled.")
            pause()
            return
        make_admin = confirm("Grant administrator privileges? (No = regular user)")
        ok, msg = user_service.set_user_role(sid, make_admin)
        print_result(ok, msg)
        pause()

    def delete_user(self):
        print_title("DELETE A USER")
        sid = self._ask_sid()
        if sid is None:
            print("Cancelled.")
            pause()
            return
        if sid == auth_service.actor():
            print_result(False, "You cannot delete the account you are logged in with.")
            pause()
            return
        if not confirm(f"Are you sure you want to delete user '{sid}'? This cannot be undone."):
            print("Deletion cancelled.")
            pause()
            return
        ok, msg = user_service.delete_user(sid)
        print_result(ok, msg)
        pause()
