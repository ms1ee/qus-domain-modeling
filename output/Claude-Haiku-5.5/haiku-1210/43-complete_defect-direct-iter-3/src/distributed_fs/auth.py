"""User authentication based on config/users.json."""

from distributed_fs import jsonstore, settings
from distributed_fs.errors import FSError


def authenticate(username, password):
    """Verify credentials; return the username or raise FSError."""
    users = jsonstore.read_json(settings.USERS_FILE, settings.DEFAULT_USERS)
    if not isinstance(users, dict):
        users = settings.DEFAULT_USERS
    record = users.get(username)
    if not isinstance(record, dict):
        raise FSError("User not found.")
    if record.get("password") != password:
        raise FSError("Incorrect password.")
    return username
