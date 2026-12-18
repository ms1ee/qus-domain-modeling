"""File metadata index (servers/metadata.json). Callers serialize writes with a lock."""

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import METADATA_PATH


class MetadataStore:
    """Stores file records: owner, name, size, sha256, timestamps."""

    def __init__(self, path=METADATA_PATH):
        self.path = path

    def _load(self):
        data = read_json(self.path, {})
        files = data.get("files") if isinstance(data, dict) else None
        return files if isinstance(files, dict) else {}

    def _save(self, files):
        write_json(self.path, {"files": files})

    def all(self):
        return dict(self._load())

    def get(self, file_id):
        return self._load().get(file_id)

    def put(self, file_id, record):
        files = self._load()
        files[file_id] = record
        self._save(files)

    def delete(self, file_id):
        files = self._load()
        if file_id in files:
            del files[file_id]
            self._save(files)

    def find_by_name(self, name):
        return [r for r in self._load().values() if r.get("name") == name]
