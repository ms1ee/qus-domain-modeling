"""User identity authentication based on the configuration file config/users.json."""

import hmac

from distributed_fs.common import DEFAULT_USERS, USERS_FILE, read_json


def load_users():
    """Return a mapping username -> password."""
    raw = read_json(USERS_FILE, {})
    users = {}
    if isinstance(raw, dict):
        for name, record in raw.items():
            if isinstance(record, dict) and "password" in record:
                users[str(name)] = str(record["password"])
    if not users:
        users = dict(DEFAULT_USERS)
    return users


def authenticate(username, password):
    """Check username and password. Returns True when the credentials match."""
    if not username or password is None:
        return False
    users = load_users()
    if username not in users:
        # Keep timing similar for unknown users.
        hmac.compare_digest(b"x", str(password).encode("utf-8"))
        return False
    return hmac.compare_digest(users[username].encode("utf-8"),
                               str(password).encode("utf-8"))
