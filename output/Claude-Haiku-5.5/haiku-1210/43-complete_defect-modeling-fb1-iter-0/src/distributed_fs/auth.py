"""User authentication based on the configuration file."""

import hmac

from distributed_fs.config import load_users


class UserStore:
    """Looks up users in config/users.json."""

    def exists(self, username):
        return username in load_users()

    def authenticate(self, username, password):
        users = load_users()
        expected = users.get(username)
        if not isinstance(expected, str) or not isinstance(password, str):
            return False
        return hmac.compare_digest(expected.encode("utf-8"), password.encode("utf-8"))
