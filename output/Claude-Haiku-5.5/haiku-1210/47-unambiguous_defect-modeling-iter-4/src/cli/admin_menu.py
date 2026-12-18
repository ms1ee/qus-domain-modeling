"""Administrator main menu and user account management."""
from cli.book_menu import make_book_menu
from cli.circulation_menu import make_circulation_menu, make_stats_menu
from cli.data_menu import make_data_menu
from cli.menu import Menu, MenuOption
from cli.prompts import ask_password, ask_validated, confirm, print_header, print_result, print_table
from cli.user_menu import make_user_menu
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [
    ("studentId", "Student ID"),
    ("name", "Name"),
    ("role", "Role"),
    ("tel", "Contact"),
    ("createTime", "Created"),
]


def _user_rows(users) -> list:
    return [
        {
            "studentId": u.studentId,
            "name": u.name,
            "role": "Administrator" if u.is_admin else "Regular user",
            "tel": u.tel or "",
            "createTime": u.createTime or "",
        }
        for u in users
    ]


def prompt_new_user():
    """Interactive registration form. Returns (success, message)."""
    print_header("Register a new user")
    sid = ask_validated("Student ID (4-20 letters/digits): ", validator.validate_student_id)
    name = ask_validated("Name (1-20 characters): ", validator.validate_name)
    password = ask_password("Password (6-20 characters, no spaces): ", validator.validate_password)
    confirm_password = ask_password("Confirm password: ")
    if confirm_password != password:
        return False, "Passwords do not match."
    tel = ask_validated("Contact phone or e-mail (optional): ", validator.validate_tel, allow_empty=True)
    return user_service.register_user(sid, name, password, tel or None)


def register_user_action():
    print_result(*prompt_new_user())
    return None


def list_users_action():
    print_table(_user_rows(user_service.get_all_users()), USER_COLUMNS)
    return None


def view_user_action():
    sid = ask_validated("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return None
    print_header(f"User: {user.studentId}")
    print(f"Name      : {user.name}")
    print(f"Role      : {'Administrator' if user.is_admin else 'Regular user'}")
    print(f"Contact   : {user.tel or '-'}")
    print(f"Created   : {user.createTime or '-'}")
    print(f"Active loans: {len(borrow_service.get_user_loans(sid))}")
    print(f"Reservations: {len(borrow_service.get_user_reservations(sid))}")
    return None


def update_user_action():
    sid = ask_validated("Student ID to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return None
    print(f"Current name: {user.name}   contact: {user.tel or '-'}")
    print("Leave a field blank to keep its current value.")
    name = ask_validated("New name: ", validator.validate_name, allow_empty=True)
    tel = ask_validated("New contact ('-' to clear): ", validator.validate_tel, allow_empty=True)
    if tel == "":
        tel_arg = None
    elif tel == "-":
        tel_arg = ""
    else:
        tel_arg = tel
    password = ask_password("New password (blank to keep): ", validator.validate_password, allow_empty=True)
    ok, message = user_service.update_user(sid, name=name or None, password=password or None, tel=tel_arg)
    print_result(ok, message)
    return None


def change_role_action():
    sid = ask_validated("Student ID: ", validator.validate_student_id)
    if sid == auth_service.current_user.studentId:
        print("You cannot change the role of the account you are logged in with.")
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return None
    current = "administrator" if user.is_admin else "regular user"
    target = "regular user" if user.is_admin else "administrator"
    if not confirm(f"'{sid}' is currently a {current}. Change to {target}?"):
        print("Role change cancelled.")
        return None
    print_result(*user_service.set_user_role(sid, not user.is_admin))
    return None


def delete_user_action():
    sid = ask_validated("Student ID to delete: ", validator.validate_student_id)
    if sid == auth_service.current_user.studentId:
        print("You cannot delete the account you are logged in with.")
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("User not found.")
        return None
    if not confirm(f"Delete user '{sid}' ({user.name})? This cannot be undone."):
        print("Deletion cancelled.")
        return None
    print_result(*user_service.delete_user(sid))
    return None


def make_user_management_menu() -> Menu:
    return Menu(
        "User Management",
        [
            MenuOption("1", "l", "List all users", list_users_action),
            MenuOption("2", "v", "View user details", view_user_action),
            MenuOption("3", "a", "Register a new user", register_user_action),
            MenuOption("4", "u", "Update user information", update_user_action),
            MenuOption("5", "p", "Change user role (permission)", change_role_action),
            MenuOption("6", "d", "Delete a user", delete_user_action),
        ],
        required_role="admin",
    )


def make_admin_menu() -> Menu:
    return Menu(
        "Administrator Menu",
        [
            MenuOption("1", "u", "User management", make_user_management_menu()),
            MenuOption("2", "k", "Book management", make_book_menu()),
            MenuOption("3", "c", "Circulation management", make_circulation_menu()),
            MenuOption("4", "s", "System statistics and charts", make_stats_menu()),
            MenuOption("5", "d", "Data import, export and backup", make_data_menu()),
            MenuOption("6", "f", "Regular user functions", make_user_menu()),
            MenuOption("7", "o", "Logout", lambda: "leave"),
        ],
        required_role="admin",
    )
