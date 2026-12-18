"""User identity authentication against config/users.json."""
import hmac

from distributed_fs import settings


def authenticate(username, password):
    """Return (ok, message)."""
    users = settings.load_users()
    if username not in users:
        return False, "Login failed: unknown user."
    stored = users[username]
    if not isinstance(stored, str) or not hmac.compare_digest(stored, password):
        return False, "Login failed: incorrect password."
    return True, "Login successful."
