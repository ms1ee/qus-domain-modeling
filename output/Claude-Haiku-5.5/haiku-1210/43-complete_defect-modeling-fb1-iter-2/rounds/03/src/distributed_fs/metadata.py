"""File metadata store (servers/metadata.json) with locked read-modify-write."""
from distributed_fs.errors import DFSError
from distributed_fs.file_lock import FileLock
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import METADATA_FILE


def make_file_id(owner, file_name):
    """Unique file identifier in the form {owner_id}_{file_name}."""
    return f"{owner}_{file_name}"


class MetadataStore:
    """Stores owner, permission, size, checksum and replica locations of files."""

    def __init__(self, owner_token, timeout):
        self.owner_token = owner_token
        self.timeout = int(timeout)

    def load(self):
        data = read_json(METADATA_FILE)
        if not isinstance(data, dict):
            data = {}
        files = data.get("files")
        if not isinstance(files, dict):
            files = {}
        return {"files": files}

    def all_files(self):
        return self.load()["files"]

    def get(self, file_id):
        return self.all_files().get(file_id)

    def update(self, mutator):
        """Run mutator(files) under the metadata lock and persist the result."""
        lock = FileLock("metadata", self.owner_token, self.timeout)
        if not lock.acquire(wait=5.0):
            raise DFSError("System busy, please retry later.")
        try:
            data = self.load()
            result = mutator(data["files"])
            write_json(METADATA_FILE, data)
            return result
        finally:
            lock.release()

    def resolve(self, user, file_name, files=None):
        """Resolve a file name to the user's own file, else another user's file."""
        if files is None:
            files = self.all_files()
        own_id = make_file_id(user, file_name)
        if own_id in files:
            return own_id, files[own_id]
        candidates = sorted(fid for fid, entry in files.items()
                            if entry.get("file_name") == file_name)
        if candidates:
            return candidates[0], files[candidates[0]]
        return None, None
