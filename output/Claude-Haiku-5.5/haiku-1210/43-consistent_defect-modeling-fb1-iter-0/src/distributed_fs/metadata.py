"""File metadata and permission store kept in config/ (JSON, lock-protected writes)."""

from distributed_fs import permissions as perms
from distributed_fs.config import METADATA_FILE, PERMISSIONS_FILE
from distributed_fs.errors import FileBusyError
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.locking import FileLock


class MetadataStore:
    """Stores file metadata (owner, size, checksum, replicas) and permission levels."""

    LOCK_WAIT = 5.0

    def __init__(self, timeout=60):
        self.timeout = timeout

    def all_files(self):
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def all_levels(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get_file(self, file_id):
        return self.all_files().get(file_id)

    def get_level(self, file_id):
        return self.all_levels().get(file_id, perms.PRIVATE)

    def resolve(self, user, name):
        """Resolve a file name to a file id: the user's own file first, otherwise another user's file."""
        files = self.all_files()
        own = f"{user}_{name}"
        if own in files:
            return own
        for file_id in sorted(files):
            if files[file_id].get("name") == name:
                return file_id
        return None

    def mutate(self, func):
        """Run func(files, levels) under the metadata lock and persist the changes."""
        lock = FileLock("metadata", self.timeout)
        if not lock.acquire(wait=self.LOCK_WAIT):
            raise FileBusyError("System is busy, please retry later.")
        try:
            files = self.all_files()
            levels = self.all_levels()
            result = func(files, levels)
            write_json(METADATA_FILE, files)
            write_json(PERMISSIONS_FILE, levels)
            return result
        finally:
            lock.release()
