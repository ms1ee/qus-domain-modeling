"""User identity authentication based on config/users.json."""
import hmac

from .config import FSError, load_users


def authenticate(username, password):
    users = load_users()
    if username not in users:
        raise FSError("Login failed: unknown username.")
    expected = str(users[username]).encode("utf-8")
    given = str(password).encode("utf-8")
    if not hmac.compare_digest(expected, given):
        raise FSError("Login failed: incorrect password.")
    return True
