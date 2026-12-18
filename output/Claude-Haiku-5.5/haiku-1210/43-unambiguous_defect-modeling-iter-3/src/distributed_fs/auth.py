"""User identity authentication based on the configuration files."""
import hmac

from distributed_fs import config


def authenticate(username, password):
    """Return True when the username/password pair matches the user config."""
    if not username or password is None:
        return False
    record = config.load_users().get(username)
    if not isinstance(record, dict):
        return False
    expected = str(record.get("password", ""))
    return hmac.compare_digest(expected, str(password))


def user_id_for(username):
    """Map a username to its user identifier (identity mapping here)."""
    return username
