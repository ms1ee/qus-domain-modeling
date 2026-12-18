"""User authentication based on the configuration file in config/."""

from distributed_fs import config
from distributed_fs.errors import FSError


class UserStore(object):
    """Reads user credentials from config/users.json."""

    def __init__(self, path=None):
        self.path = path or config.USERS_FILE

    def _load(self):
        data = config.read_json(self.path, config.DEFAULT_USERS)
        return data if isinstance(data, dict) else {}

    def exists(self, username):
        return username in self._load()

    def usernames(self):
        return sorted(self._load().keys())

    def authenticate(self, username, password):
        """Return the user ID (the username) or raise FSError."""
        record = self._load().get(username)
        if not isinstance(record, dict):
            raise FSError("User not found.")
        if record.get("password") != password:
            raise FSError("Invalid password.")
        return username
