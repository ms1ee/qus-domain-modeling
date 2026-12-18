"""User authentication against config/users.json."""

from distributed_fs import config


class AuthError(Exception):
    """Authentication failure."""


def authenticate(username, password):
    users = config.load_users()
    if username not in users:
        raise AuthError("User does not exist.")
    if str(users[username]) != str(password):
        raise AuthError("Incorrect password.")
    return username
