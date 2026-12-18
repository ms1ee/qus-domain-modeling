"""File metadata index stored in servers/index.json."""

import datetime

from distributed_fs.filelock import read_json, update_json
from distributed_fs.paths import INDEX_FILE

INDEX_LOCK = "index_json"


def now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def get_index():
    return read_json(INDEX_FILE, {})


def get_entry(file_id):
    return get_index().get(file_id)


def find_file(username, file_name):
    """Resolve a file name to a file identifier.

    The current user's own file takes precedence; otherwise another user's
    file with the same name is returned (first in sorted order).
    """
    index = get_index()
    own_id = f"{username}_{file_name}"
    if own_id in index and index[own_id].get("owner") == username:
        return own_id
    for file_id in sorted(index):
        entry = index[file_id]
        if entry.get("file_name") == file_name and entry.get("owner") != username:
            return file_id
    return None


def create_entry(file_id, entry):
    """Atomically add an entry; returns False if it already exists."""
    def mutate(data):
        if file_id in data:
            return False
        data[file_id] = entry
        return True
    return update_json(INDEX_FILE, {}, mutate, INDEX_LOCK)


def update_entry(file_id, **fields):
    def mutate(data):
        if file_id in data:
            data[file_id].update(fields)
    update_json(INDEX_FILE, {}, mutate, INDEX_LOCK)


def remove_entry(file_id):
    def mutate(data):
        data.pop(file_id, None)
    update_json(INDEX_FILE, {}, mutate, INDEX_LOCK)
