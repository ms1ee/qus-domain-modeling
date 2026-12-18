"""File metadata (owner, name, size, checksum, timestamps) in servers/metadata.json."""
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.lockfile import SYSTEM_BUSY_MESSAGE, locked
from distributed_fs.paths import METADATA_FILE


class MetadataStore:
    def __init__(self, operation_timeout):
        self.timeout = float(operation_timeout)

    @staticmethod
    def _load():
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def all(self):
        return self._load()

    def get(self, file_id):
        return self._load().get(file_id)

    def put(self, file_id, record):
        with locked("metadata", self.timeout, 5.0, SYSTEM_BUSY_MESSAGE):
            data = self._load()
            data[file_id] = record
            write_json(METADATA_FILE, data)

    def update(self, file_id, **fields):
        with locked("metadata", self.timeout, 5.0, SYSTEM_BUSY_MESSAGE):
            data = self._load()
            if file_id in data:
                data[file_id].update(fields)
                write_json(METADATA_FILE, data)

    def delete(self, file_id):
        with locked("metadata", self.timeout, 5.0, SYSTEM_BUSY_MESSAGE):
            data = self._load()
            if file_id in data:
                del data[file_id]
                write_json(METADATA_FILE, data)
