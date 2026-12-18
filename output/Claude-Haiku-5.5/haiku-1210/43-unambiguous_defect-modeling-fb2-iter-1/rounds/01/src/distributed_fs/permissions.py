"""Permission levels (full, writable, readonly, private) and access verification."""

from distributed_fs import config, logger
from distributed_fs.filelock import ResourceLock
from distributed_fs.protocol import FSError, STATUS_BUSY

# Rules: "any" = every user, "owner" = file owner only, "none" = nobody.
RULES = {
    "full": {"read": "any", "write": "any", "delete": "any"},
    "writable": {"read": "any", "write": "any", "delete": "none"},
    "readonly": {"read": "any", "write": "none", "delete": "none"},
    "private": {"read": "owner", "write": "owner", "delete": "owner"},
}


def get_level(identifier):
    levels = config.read_json(config.PERMISSIONS_FILE, {})
    if not isinstance(levels, dict):
        return "private"
    return levels.get(identifier, "private")


def is_allowed(user_id, owner, level, action):
    rule = RULES.get(level, RULES["private"]).get(action, "none")
    if rule == "any":
        return True
    if rule == "owner":
        return user_id == owner
    return False


def check(user_id, owner, identifier, action, client_id="-"):
    """Verify an access and record the verification in the operation log."""
    level = get_level(identifier)
    allowed = is_allowed(user_id, owner, level, action)
    logger.log_operation(user_id, client_id, f"PERMISSION_CHECK:{action}", identifier, level,
                         "GRANTED" if allowed else "DENIED")
    return allowed


def _update_levels(mutator):
    lock = ResourceLock("permissions", config.DEFAULT_SYSTEM_CONFIG["operation_timeout"])
    if not lock.acquire(wait=5.0):
        raise FSError("Permission store is busy, please retry later.", STATUS_BUSY)
    try:
        levels = config.read_json(config.PERMISSIONS_FILE, {})
        if not isinstance(levels, dict):
            levels = {}
        mutator(levels)
        config.write_json(config.PERMISSIONS_FILE, levels)
    finally:
        lock.release()


def set_level(identifier, level):
    _update_levels(lambda levels: levels.__setitem__(identifier, level))


def remove_level(identifier):
    _update_levels(lambda levels: levels.pop(identifier, None))
