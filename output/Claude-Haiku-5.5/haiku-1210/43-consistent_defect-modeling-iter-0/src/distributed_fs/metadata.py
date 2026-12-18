"""File metadata store (servers/metadata.json) guarded by a lock."""

from contextlib import contextmanager

from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import METADATA_FILE


class FileMetadataStore:
    def __init__(self, timeout):
        self.timeout = float(timeout)

    @staticmethod
    def _load():
        data = read_json(METADATA_FILE, {"files": {}})
        files = data.get("files") if isinstance(data, dict) else None
        return files if isinstance(files, dict) else {}

    def snapshot(self):
        """Return a copy-safe view of all file records keyed by file_id."""
        return self._load()

    @contextmanager
    def transaction(self):
        """Lock metadata, yield the files dict, and save it if the block succeeds."""
        with FileLock("metadata", timeout=self.timeout, wait=5.0):
            files = self._load()
            yield files
            write_json(METADATA_FILE, {"files": files})
