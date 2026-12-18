"""File metadata and permission records stored in config/permissions.json."""
from distributed_fs import paths
from distributed_fs.jsonstore import read_json, write_json_atomic
from distributed_fs.locking import ResourceLock


class FileIndex:
    def __init__(self, timeout=30):
        self.timeout = timeout

    @staticmethod
    def load():
        """Return {file_id: metadata}."""
        data = read_json(paths.PERMISSIONS_FILE, {})
        files = data.get("files", {}) if isinstance(data, dict) else {}
        return files if isinstance(files, dict) else {}

    def mutate(self, func):
        """Run func(files) under the index lock and persist the result."""
        with ResourceLock("file_index", self.timeout):
            files = self.load()
            result = func(files)
            write_json_atomic(paths.PERMISSIONS_FILE, {"files": files})
            return result

    def reset(self):
        with ResourceLock("file_index", self.timeout):
            write_json_atomic(paths.PERMISSIONS_FILE, {"files": {}})
