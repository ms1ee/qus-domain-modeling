"""User identity authentication based on the configuration file."""
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import load_json
from distributed_fs.paths import USERS_FILE


def check_credentials(username, password):
    data = load_json(USERS_FILE, {})
    users = data.get("users", {}) if isinstance(data, dict) else {}
    if username not in users:
        raise FSError("User not found.")
    if users[username] != password:
        raise FSError("Incorrect password.")
    return username
