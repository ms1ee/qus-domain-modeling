"""Storage server tier: one replica directory per server.

Files are stored at servers/<server_id>/<owner_id>/<owner_id>_<file_name>.
"""

import os


class StorageServer:
    """A storage server backed by a local directory."""

    def __init__(self, server_id, root):
        self.server_id = server_id
        self.root = root

    def is_healthy(self):
        """Health check: the server directory exists and is accessible."""
        return os.path.isdir(self.root) and os.access(self.root, os.R_OK | os.W_OK)

    def _path(self, owner, file_id):
        return os.path.join(self.root, owner, file_id)

    def exists(self, owner, file_id):
        return os.path.isfile(self._path(owner, file_id))

    def write(self, owner, file_id, content):
        """Write the replica atomically."""
        owner_dir = os.path.join(self.root, owner)
        os.makedirs(owner_dir, exist_ok=True)
        path = self._path(owner, file_id)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        os.replace(tmp_path, path)

    def read(self, owner, file_id):
        """Return the replica content, or None if missing or unreadable."""
        try:
            with open(self._path(owner, file_id), encoding="utf-8", newline="") as fh:
                return fh.read()
        except OSError:
            return None

    def delete(self, owner, file_id):
        """Remove the replica if present."""
        try:
            os.remove(self._path(owner, file_id))
        except FileNotFoundError:
            pass
