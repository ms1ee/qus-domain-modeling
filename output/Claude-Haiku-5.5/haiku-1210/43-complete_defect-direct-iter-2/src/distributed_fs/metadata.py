"""File metadata store (servers/metadata.json)."""
from distributed_fs import paths
from distributed_fs.fileutil import read_json, write_json_atomic
from distributed_fs.locks import FileLock


class MetadataStore:
    def __init__(self, path=None, timeout=30.0):
        self.path = path or paths.METADATA_FILE
        self.timeout = float(timeout)

    def lock(self, wait=5.0):
        """Context manager guarding read-modify-write sequences."""
        return FileLock("metadata", timeout=self.timeout, wait=wait)

    def all(self):
        data = read_json(self.path, {"files": {}})
        files = data.get("files")
        return dict(files) if isinstance(files, dict) else {}

    def get(self, file_id):
        return self.all().get(file_id)

    def put(self, file_id, record):
        files = self.all()
        files[file_id] = record
        self._save(files)

    def remove(self, file_id):
        files = self.all()
        files.pop(file_id, None)
        self._save(files)

    def _save(self, files):
        write_json_atomic(self.path, {"files": files})
