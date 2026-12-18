"""User identity authentication based on config/users.json."""
import hmac

from distributed_fs import settings


def load_users():
    users = settings.read_json(settings.USERS_FILE, settings.DEFAULT_USERS)
    if not isinstance(users, dict):
        return dict(settings.DEFAULT_USERS)
    return users


def authenticate(username, password):
    users = load_users()
    if username not in users:
        return False
    expected = str(users[username]).encode("utf-8")
    supplied = str(password).encode("utf-8")
    return hmac.compare_digest(expected, supplied)
