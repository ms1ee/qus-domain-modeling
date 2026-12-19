"""File index: ownership, permission level, size, and replica metadata."""

from distributed_fs.config import read_json, write_json
from distributed_fs.locking import ResourceLock
from distributed_fs.paths import FILE_INDEX_FILE


def make_file_id(owner, file_name):
    """File identifier in the {owner_id}_{file_name} format."""
    return f"{owner}_{file_name}"


class FileIndex:
    """Stored in config/file_index.json as {"files": {file_id: entry}}."""

    def __init__(self, timeout=30, path=FILE_INDEX_FILE):
        self.path = path
        self.timeout = int(timeout)

    def _lock(self):
        return ResourceLock(
            "file_index",
            timeout=self.timeout,
            busy_message="File index is busy, please retry later.",
            wait=5.0,
        )

    def all(self):
        data = read_json(self.path, {})
        files = data.get("files") if isinstance(data, dict) else None
        return files if isinstance(files, dict) else {}

    def _save(self, files):
        write_json(self.path, {"files": files})

    def get(self, file_id):
        return self.all().get(file_id)

    def put(self, file_id, entry):
        with self._lock():
            files = self.all()
            files[file_id] = entry
            self._save(files)

    def remove(self, file_id):
        with self._lock():
            files = self.all()
            files.pop(file_id, None)
            self._save(files)

    def clear(self):
        with self._lock():
            self._save({})

    def resolve(self, current_user, file_name):
        """Find a file by name: the current user's own file first, then another user's."""
        files = self.all()
        own = files.get(make_file_id(current_user, file_name))
        if own is not None:
            return own
        others = sorted(
            (e for e in files.values()
             if e.get("file_name") == file_name and e.get("owner") != current_user),
            key=lambda e: e.get("owner", ""),
        )
        return others[0] if others else None
