"""Access control rules for the four permission levels.

Levels:
  full     - others may read, write and delete
  writable - others may read and write, but not delete
  readonly - others may only read
  private  - only the owner may access
The owner always has full access to their own files.
"""


def can_access(user, owner, level, operation):
    if user == owner:
        return True
    if level == "full":
        return operation in ("read", "write", "delete")
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False
