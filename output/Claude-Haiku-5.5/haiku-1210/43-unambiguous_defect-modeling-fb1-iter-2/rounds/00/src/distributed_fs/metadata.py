"""File index (servers/index.json) and permission table (config/permissions.json)."""

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import INDEX_FILE, PERMISSIONS_FILE


def load_index():
    data = read_json(INDEX_FILE, {})
    return data if isinstance(data, dict) else {}


def save_index(index):
    write_json(INDEX_FILE, index)


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(levels):
    write_json(PERMISSIONS_FILE, levels)


def resolve_file(username, file_name, index):
    """Return the file id for file_name: the user's own file first, then any owner's file."""
    own_id = f"{username}_{file_name}"
    if own_id in index:
        return own_id
    for file_id in sorted(index):
        if index[file_id].get("file_name") == file_name:
            return file_id
    return None


def file_level(levels, file_id):
    entry = levels.get(file_id, {})
    if isinstance(entry, dict):
        return entry.get("level", "private")
    return "private"
