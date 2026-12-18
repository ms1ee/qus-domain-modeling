"""Error type used to report user-visible failures."""


class FSError(Exception):
    """A failure whose message is shown to the user.

    code follows HTTP-like status conventions (200 success, 401 not logged in,
    403 permission denied, 404 not found, 409 conflict, 423 locked, etc.).
    """

    def __init__(self, message, code=400):
        super().__init__(message)
        self.message = message
        self.code = code
