"""File metadata store (owner, permission, size, checksum, replica locations)."""

from distributed_fs.errors import FileSystemError
from distributed_fs.locks import FileLock
from distributed_fs.settings import (
    METADATA_FILE,
    OPERATION_TIMEOUT,
    read_json,
    write_json_atomic,
)


class MetadataStore:
    """JSON-backed metadata keyed by file identifier."""

    def __init__(self, timeout=OPERATION_TIMEOUT):
        self.timeout = timeout

    @staticmethod
    def _load():
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def all(self):
        return self._load()

    def get(self, file_id):
        return self._load().get(file_id)

    def _transaction(self, func):
        lock = FileLock("metadata", self.timeout)
        if not lock.acquire():
            raise FileSystemError("Metadata is busy. Please retry later.")
        try:
            data = self._load()
            result = func(data)
            write_json_atomic(METADATA_FILE, data)
            return result
        finally:
            lock.release()

    def put(self, file_id, record):
        def mutate(data):
            data[file_id] = record
        self._transaction(mutate)

    def update(self, file_id, fields):
        def mutate(data):
            if file_id in data:
                data[file_id].update(fields)
        self._transaction(mutate)

    def remove(self, file_id):
        def mutate(data):
            data.pop(file_id, None)
        self._transaction(mutate)
