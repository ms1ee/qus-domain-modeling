"""User identity authentication based on config/users.json."""
import hmac

from distributed_fs.config import load_users


def authenticate(username, password):
    """Return True when the username and password match the configuration."""
    info = load_users().get(username)
    if not isinstance(info, dict):
        return False
    return hmac.compare_digest(str(info.get("password", "")), str(password))


def user_exists(username):
    return username in load_users()
