"""User authentication based on config/users.json."""
import hmac

from distributed_fs.config import USERS_FILE
from distributed_fs.utils import read_json


class UserStore:
    """Reads usernames and passwords from the configuration file."""

    def _users(self):
        data = read_json(USERS_FILE, {})
        users = data.get("users", {}) if isinstance(data, dict) else {}
        return users if isinstance(users, dict) else {}

    def names(self):
        return sorted(self._users())

    def check(self, username, password):
        """Return None when credentials are valid, otherwise an error message."""
        users = self._users()
        if username not in users:
            return "User does not exist."
        stored = users[username]
        if isinstance(stored, dict):
            stored = stored.get("password", "")
        if not isinstance(stored, str) or not hmac.compare_digest(
                stored.encode("utf-8"), str(password).encode("utf-8")):
            return "Incorrect password."
        return None
