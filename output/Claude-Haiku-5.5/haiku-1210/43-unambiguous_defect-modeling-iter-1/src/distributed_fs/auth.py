"""User identity authentication against config/users.json."""

import hmac

from distributed_fs.config_store import load_users


def authenticate(username, password):
    users = load_users()
    if username not in users:
        return False
    return hmac.compare_digest(str(users[username]), str(password))
