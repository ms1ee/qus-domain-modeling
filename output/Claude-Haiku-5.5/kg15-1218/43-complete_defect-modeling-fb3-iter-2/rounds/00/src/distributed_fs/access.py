"""Permission levels and access verification rules.

Owner: always allowed.
full:      everyone may read, write and delete.
writable:  everyone may read and write, only the owner may delete.
readonly:  everyone may read, only the owner may write or delete.
private:   only the owner may access the file.
"""

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")


def is_allowed(operation, user, owner, level):
    if user == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False
