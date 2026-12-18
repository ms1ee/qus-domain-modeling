"""Storage servers, metadata and data redundancy.

Every file is stored on each configured storage server at
servers/server{id}/{owner}/{owner}_{file_name}. Writes are synchronous to all
reachable servers. Missing or corrupted replicas are rebuilt from a valid copy.
"""

import hashlib
import os
import time

from distributed_fs.errors import FSError
from distributed_fs.fileio import load_json, save_json, write_text_atomic


def checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class MetadataStore:
    """File metadata kept in servers/metadata.json."""

    def __init__(self, path):
        self.path = path

    def load(self):
        data = load_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def save(self, metadata):
        save_json(self.path, metadata)


class StorageManager:
    def __init__(self, server_dirs):
        self.server_dirs = list(server_dirs)

    @staticmethod
    def server_name(server_dir):
        return os.path.basename(os.path.normpath(server_dir))

    def server_names(self):
        return [self.server_name(d) for d in self.server_dirs]

    @staticmethod
    def _accessible(server_dir):
        return os.path.isdir(server_dir) and os.access(server_dir, os.R_OK | os.W_OK)

    def health(self):
        """Health check by directory accessibility: {server_name: bool}."""
        return {self.server_name(d): self._accessible(d) for d in self.server_dirs}

    def replica_path(self, server_dir, owner, file_id):
        return os.path.join(server_dir, owner, file_id)

    @staticmethod
    def _read(path):
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    @staticmethod
    def _write(path, text):
        write_text_atomic(path, text)

    def write_replicas(self, owner, file_id, content):
        """Synchronously write the file to every reachable server. Returns server names."""
        written = []
        for d in self.server_dirs:
            try:
                self._write(self.replica_path(d, owner, file_id), content)
                written.append(self.server_name(d))
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_any(self, owner, file_id):
        for d in self.server_dirs:
            text = self._read(self.replica_path(d, owner, file_id))
            if text is not None:
                return text
        raise FSError("File data is unavailable on all storage servers.")

    def repair(self, owner, file_id, content):
        """Rewrite replicas that are missing or differ from the valid content."""
        recovered = []
        for d in self.server_dirs:
            path = self.replica_path(d, owner, file_id)
            if self._read(path) == content:
                continue
            try:
                self._write(path, content)
                recovered.append(self.server_name(d))
            except OSError:
                continue
        return recovered

    def present_replicas(self, owner, file_id):
        return [
            self.server_name(d)
            for d in self.server_dirs
            if os.path.isfile(self.replica_path(d, owner, file_id))
        ]

    def delete_replicas(self, owner, file_id):
        for d in self.server_dirs:
            try:
                os.remove(self.replica_path(d, owner, file_id))
            except OSError:
                pass

    def check_integrity(self, metadata):
        """Verify every replica of every file, rebuilding bad replicas from a valid one."""
        records = []
        for file_id in sorted(metadata):
            entry = metadata[file_id]
            owner = entry.get("owner", "")
            expected = entry.get("checksum", "")
            started = time.monotonic()
            texts = {}
            for d in self.server_dirs:
                texts[self.server_name(d)] = self._read(self.replica_path(d, owner, file_id))
            statuses = {}
            for name, text in texts.items():
                if text is None:
                    statuses[name] = "MISSING"
                elif checksum(text) == expected:
                    statuses[name] = "OK"
                else:
                    statuses[name] = "CORRUPTED"
            reference = next(
                (t for t in texts.values() if t is not None and checksum(t) == expected),
                None,
            )
            needs = [n for n, s in statuses.items() if s != "OK"]
            recovered = []
            if reference is None:
                result = "CORRUPTED: no valid replica"
            else:
                for d in self.server_dirs:
                    name = self.server_name(d)
                    if name not in needs:
                        continue
                    try:
                        self._write(self.replica_path(d, owner, file_id), reference)
                    except OSError:
                        continue
                    recovered.append(name)
                    statuses[name] = "RECOVERED"
                if not needs:
                    result = "CONSISTENT"
                elif len(recovered) == len(needs):
                    result = "RECOVERED"
                else:
                    result = "PARTIALLY RECOVERED"
            records.append({
                "file_id": file_id,
                "owner": owner,
                "file_name": entry.get("file_name", file_id),
                "replicas": statuses,
                "result": result,
                "recovered": recovered,
                "recovery_time": time.monotonic() - started,
            })
        return records
