"""File catalog: metadata (owner, permission, size, checksum, replicas) of every file.

Stored in servers/catalog.json so that it is removed together with the stored data.
"""

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import JsonStore
from distributed_fs.paths import CATALOG_FILE


def _empty():
    return {"files": {}}


class Catalog:
    def __init__(self, wait=30.0, stale_after=30.0):
        self.store = JsonStore(CATALOG_FILE, _empty, wait, stale_after)

    def files(self):
        files = self.store.read().get("files", {})
        return dict(files) if isinstance(files, dict) else {}

    def get(self, ident):
        return self.files().get(ident)

    def lookup(self, username, name):
        """Resolve a file name for a user: own file first, then another owner's file.

        Returns (identifier, metadata) or (None, None).
        """
        files = self.files()
        own = f"{username}_{name}"
        if own in files and files[own].get("name") == name:
            return own, files[own]
        for ident in sorted(files):
            if files[ident].get("name") == name:
                return ident, files[ident]
        return None, None

    def add(self, ident, meta):
        def mutate(data):
            files = data.setdefault("files", {})
            if ident in files:
                raise FSError("File already exists.")
            files[ident] = meta

        self.store.update(mutate)

    def modify(self, ident, changes):
        def mutate(data):
            files = data.setdefault("files", {})
            if ident not in files:
                raise FSError("File not found.")
            files[ident].update(changes)

        self.store.update(mutate)

    def remove(self, ident):
        def mutate(data):
            data.setdefault("files", {}).pop(ident, None)

        self.store.update(mutate)
