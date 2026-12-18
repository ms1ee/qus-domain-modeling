"""File metadata registry (config/file_registry.json)."""

from distributed_fs.fsutils import load_json, save_json
from distributed_fs.locks import file_lock
from distributed_fs.paths import REGISTRY_FILE

REGISTRY_LOCK = "file_registry"


class FileRegistry:
    """Metadata per file identifier: owner, name, permission, size, checksum, replicas..."""

    def all(self):
        data = load_json(REGISTRY_FILE, {})
        return data if isinstance(data, dict) else {}

    def get(self, ident):
        return self.all().get(ident)

    def put(self, ident, entry):
        with file_lock(REGISTRY_LOCK, timeout=5.0,
                       busy_message="Metadata registry is busy, please retry later."):
            data = self.all()
            data[ident] = entry
            save_json(REGISTRY_FILE, data)

    def update_fields(self, ident, **fields):
        with file_lock(REGISTRY_LOCK, timeout=5.0,
                       busy_message="Metadata registry is busy, please retry later."):
            data = self.all()
            if ident in data:
                data[ident].update(fields)
                save_json(REGISTRY_FILE, data)

    def remove(self, ident):
        with file_lock(REGISTRY_LOCK, timeout=5.0,
                       busy_message="Metadata registry is busy, please retry later."):
            data = self.all()
            data.pop(ident, None)
            save_json(REGISTRY_FILE, data)

    def reset(self):
        with file_lock(REGISTRY_LOCK, timeout=5.0,
                       busy_message="Metadata registry is busy, please retry later."):
            save_json(REGISTRY_FILE, {})
