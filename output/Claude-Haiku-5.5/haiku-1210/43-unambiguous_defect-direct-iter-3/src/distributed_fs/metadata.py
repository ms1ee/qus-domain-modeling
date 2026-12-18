"""File index (owner, size, version, replicas) and permission table.

- config/file_index.json : {file_id: {owner, name, size, sha256, version, ...}}
- config/permissions.json: {file_id: "full" | "writable" | "readonly" | "private"}

File identifiers follow the ``{owner_id}_{file_name}`` format.
"""

from distributed_fs.locks import FileLock
from distributed_fs.paths import FILE_INDEX_FILE, PERMISSIONS_FILE, read_json, write_json

LEVELS = ("full", "writable", "readonly", "private")


class MetadataStore:
    def __init__(self, timeout):
        self.timeout = float(timeout)

    def _lock(self):
        return FileLock(
            "metadata-index",
            self.timeout,
            wait=True,
            busy_message="Metadata store is busy, please retry later.",
        )

    @staticmethod
    def _index():
        data = read_json(FILE_INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _perms():
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        return self._index().get(file_id)

    def all_files(self):
        return self._index()

    def permission(self, file_id):
        return self._perms().get(file_id, "private")

    def create(self, file_id, record, level):
        with self._lock():
            index = self._index()
            perms = self._perms()
            index[file_id] = record
            perms[file_id] = level
            write_json(FILE_INDEX_FILE, index)
            write_json(PERMISSIONS_FILE, perms)

    def update(self, file_id, record):
        with self._lock():
            index = self._index()
            index[file_id] = record
            write_json(FILE_INDEX_FILE, index)

    def remove(self, file_id):
        with self._lock():
            index = self._index()
            perms = self._perms()
            index.pop(file_id, None)
            perms.pop(file_id, None)
            write_json(FILE_INDEX_FILE, index)
            write_json(PERMISSIONS_FILE, perms)

    def reset(self):
        """Clear all file records and permissions."""
        with self._lock():
            write_json(FILE_INDEX_FILE, {})
            write_json(PERMISSIONS_FILE, {})

    def resolve(self, user, name):
        """Resolve a file name for ``user``.

        The user's own file wins. Otherwise the first matching file owned by
        another user (in sorted order) is returned. Returns None if not found.
        """
        index = self._index()
        own_id = f"{user}_{name}"
        if own_id in index:
            return own_id
        matches = sorted(
            fid
            for fid, rec in index.items()
            if isinstance(rec, dict) and rec.get("name") == name and rec.get("owner") != user
        )
        return matches[0] if matches else None
