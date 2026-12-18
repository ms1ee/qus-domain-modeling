"""File metadata index stored in servers/metadata.json."""
from distributed_fs.fileutil import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import METADATA_FILE


class FileIndex:
    @staticmethod
    def _lock():
        return FileLock(
            "metadata",
            owner="file-index",
            timeout=5.0,
            stale_after=30.0,
            busy_message="File index is busy, please retry later.",
        )

    @staticmethod
    def all():
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        record = self.all().get(file_id)
        return record if isinstance(record, dict) else None

    def put(self, file_id, record):
        with self._lock():
            data = self.all()
            data[file_id] = record
            write_json(METADATA_FILE, data)

    def remove(self, file_id):
        with self._lock():
            data = self.all()
            data.pop(file_id, None)
            write_json(METADATA_FILE, data)
