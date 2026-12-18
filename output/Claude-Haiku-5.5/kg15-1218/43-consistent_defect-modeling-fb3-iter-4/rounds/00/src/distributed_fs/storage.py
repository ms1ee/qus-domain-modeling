"""Storage servers with three-way replication, health checks and recovery.

Layout: servers/<server_id>/<owner>/<file_id> holds file content and
servers/<server_id>/<owner>/<file_id>.meta holds file metadata.
"""
import os
from collections import Counter

from distributed_fs import paths
from distributed_fs.config_store import read_json, write_json
from distributed_fs.errors import FSError


class StorageCluster:
    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    # ----- paths and health -------------------------------------------------
    def server_dir(self, server_id):
        return os.path.join(paths.SERVERS_DIR, server_id)

    def is_healthy(self, server_id):
        directory = self.server_dir(server_id)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def health_status(self):
        return {sid: ("online" if self.is_healthy(sid) else "offline")
                for sid in self.server_ids}

    def _content_path(self, server_id, meta):
        return os.path.join(self.server_dir(server_id), meta["owner"], meta["file_id"])

    def _meta_path(self, server_id, meta):
        return self._content_path(server_id, meta) + ".meta"

    def _has_content(self, server_id, meta):
        return self.is_healthy(server_id) and os.path.isfile(self._content_path(server_id, meta))

    def locate(self, meta):
        """Servers currently holding a usable copy of the file."""
        return [sid for sid in self.server_ids if self._has_content(sid, meta)]

    def files_on(self, server_id, metas):
        return [m["file_id"] for m in metas if self._has_content(server_id, m)]

    # ----- low-level helpers -----------------------------------------------
    @staticmethod
    def _read_text(path):
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return None

    def _write_copy(self, server_id, meta, content):
        owner_dir = os.path.join(self.server_dir(server_id), meta["owner"])
        os.makedirs(owner_dir, exist_ok=True)
        with open(self._content_path(server_id, meta), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        write_json(self._meta_path(server_id, meta), meta)

    def _reference(self, meta):
        """Most common content among available copies, or None."""
        contents = []
        for sid in self.server_ids:
            if self._has_content(sid, meta):
                text = self._read_text(self._content_path(sid, meta))
                if text is not None:
                    contents.append(text)
        if not contents:
            return None
        return Counter(contents).most_common(1)[0][0]

    # ----- public operations -----------------------------------------------
    def list_metadata(self):
        """Return a mapping file_id -> metadata gathered from healthy servers."""
        index = {}
        for sid in self.server_ids:
            if not self.is_healthy(sid):
                continue
            base = self.server_dir(sid)
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for name in sorted(os.listdir(owner_dir)):
                    if not name.endswith(".meta"):
                        continue
                    meta = read_json(os.path.join(owner_dir, name))
                    if isinstance(meta, dict) and "file_id" in meta:
                        index.setdefault(meta["file_id"], meta)
        return index

    def write_content(self, meta, content):
        """Synchronously write content and metadata to every server."""
        meta["size"] = len(content.encode("utf-8"))
        written = []
        for sid in self.server_ids:
            try:
                os.makedirs(self.server_dir(sid), exist_ok=True)
                self._write_copy(sid, meta, content)
                written.append(sid)
            except OSError:
                continue
        if not written:
            raise FSError("Write failed: no storage server is available.")
        return written

    def read_content(self, meta):
        for sid in self.server_ids:
            if self._has_content(sid, meta):
                text = self._read_text(self._content_path(sid, meta))
                if text is not None:
                    return text
        raise FSError("No available replica for this file.")

    def delete_copies(self, meta):
        for sid in self.server_ids:
            for path in (self._content_path(sid, meta), self._meta_path(sid, meta)):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def replica_status(self, meta):
        """Return server_id -> consistent / missing / inconsistent / offline / unavailable."""
        reference = self._reference(meta)
        status = {}
        for sid in self.server_ids:
            path = self._content_path(sid, meta)
            if not self.is_healthy(sid):
                status[sid] = "offline"
            elif not os.path.isfile(path):
                status[sid] = "missing"
            elif reference is None:
                status[sid] = "unavailable"
            else:
                text = self._read_text(path)
                status[sid] = "consistent" if text == reference else "inconsistent"
        return status

    def recover(self, meta):
        """Rebuild missing or inconsistent replicas from the reference copy."""
        reference = self._reference(meta)
        if reference is None:
            return []
        size_meta = dict(meta)
        size_meta["size"] = len(reference.encode("utf-8"))
        recovered = []
        for sid in self.server_ids:
            current = None
            if self._has_content(sid, meta):
                current = self._read_text(self._content_path(sid, meta))
            meta_ok = os.path.isfile(self._meta_path(sid, meta)) if self.is_healthy(sid) else False
            if current == reference and meta_ok:
                continue
            try:
                os.makedirs(self.server_dir(sid), exist_ok=True)
                self._write_copy(sid, size_meta, reference)
                recovered.append(sid)
            except OSError:
                continue
        return recovered
