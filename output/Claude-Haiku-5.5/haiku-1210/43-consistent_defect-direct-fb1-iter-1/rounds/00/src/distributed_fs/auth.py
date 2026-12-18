"""User identity authentication based on config/users.json."""

from distributed_fs.fsutils import load_json
from distributed_fs.paths import DEFAULT_USERS, USERS_FILE


class UserStore:
    def _load(self):
        data = load_json(USERS_FILE, DEFAULT_USERS)
        return data if isinstance(data, dict) else {}

    def exists(self, username):
        return username in self._load()

    def authenticate(self, username, password):
        info = self._load().get(username)
        return isinstance(info, dict) and info.get("password") == password
