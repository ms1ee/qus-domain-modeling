"""Permission checks performed by menus before invoking business operations."""
from cli.console import print_error
from services.auth_service import auth_service


def require_login():
    if not auth_service.is_logged_in():
        print_error("Please log in first.")
        return False
    return True


def require_admin():
    if not auth_service.is_admin():
        print_error("Administrator privileges are required for this function.")
        return False
    return True
