"""File registry: metadata (config/file_metadata.json) and permissions
(config/permissions.json, keyed by file identifier)."""

import copy
import time

from . import paths
from .config import read_json, write_json
from .locking import FileLock

DEFAULT_PERMISSION = "private"


class FileRegistry:
    """Tracks file owners, metadata, replica locations and permission levels."""

    def __init__(self, timeout):
        self.timeout = timeout

    def _lock(self):
        return FileLock(
            "registry",
            timeout=self.timeout,
            wait=5.0,
            busy_message="File registry is busy. Please retry later.",
        )

    @staticmethod
    def _load_meta():
        data = read_json(paths.METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _load_perms():
        data = read_json(paths.PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _save(meta, perms):
        write_json(paths.METADATA_FILE, meta)
        write_json(paths.PERMISSIONS_FILE, perms)

    @staticmethod
    def _compose(file_id, meta, perms):
        info = copy.deepcopy(meta[file_id])
        info["file_id"] = file_id
        info["permission"] = perms.get(file_id, DEFAULT_PERMISSION)
        return info

    def get(self, file_id):
        meta = self._load_meta()
        if file_id not in meta:
            return None
        return self._compose(file_id, meta, self._load_perms())

    def resolve(self, username, name):
        """Find a file id for name: current user's file first, then any owner's."""
        meta = self._load_meta()
        own_id = f"{username}_{name}"
        if own_id in meta:
            return own_id
        for file_id in sorted(meta):
            if meta[file_id].get("name") == name:
                return file_id
        return None

    def list_all(self):
        meta = self._load_meta()
        perms = self._load_perms()
        return {fid: self._compose(fid, meta, perms) for fid in sorted(meta)}

    def add(self, file_id, owner, name, permission, size, replicas):
        with self._lock():
            meta = self._load_meta()
            perms = self._load_perms()
            now = time.time()
            meta[file_id] = {
                "owner": owner,
                "name": name,
                "created": now,
                "modified": now,
                "size": size,
                "replicas": list(replicas),
            }
            perms[file_id] = permission
            self._save(meta, perms)

    def update(self, file_id, **fields):
        with self._lock():
            meta = self._load_meta()
            perms = self._load_perms()
            if file_id not in meta:
                return
            meta[file_id].update(fields)
            meta[file_id]["modified"] = time.time()
            self._save(meta, perms)

    def remove(self, file_id):
        with self._lock():
            meta = self._load_meta()
            perms = self._load_perms()
            meta.pop(file_id, None)
            perms.pop(file_id, None)
            self._save(meta, perms)

    def reset(self):
        with self._lock():
            self._save({}, {})
