"""Storage servers, replication, health checks, recovery and integrity."""
import collections
import os

from distributed_fs.config import METADATA_FILE, SERVER_NAMES, SERVERS_DIR, read_json, write_json_atomic
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock


def identifier(owner, file_name):
    """Unique file identifier in the format {owner_id}_{file_name}."""
    return f"{owner}_{file_name}"


def _read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_text_atomic(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
    os.replace(tmp_path, path)


class StorageManager:
    """Manages replicated file storage across storage server directories."""

    def __init__(self, system_config, timeout=30.0):
        servers = list(system_config.get("storage_servers", SERVER_NAMES))
        factor = max(1, int(system_config.get("replication_factor", 2)))
        self.server_names = servers[:factor]
        self.timeout = float(timeout)

    # ---- paths and health -------------------------------------------------

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def is_available(self, server):
        """Health check: the server directory must exist and be accessible."""
        directory = self.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def replica_path(self, server, owner, file_name):
        return os.path.join(self.server_dir(server), owner, identifier(owner, file_name))

    def replica_label(self, server, owner, file_name):
        return f"servers/{server}/{owner}/{identifier(owner, file_name)}"

    def _replica_exists(self, server, meta):
        return self.is_available(server) and os.path.isfile(
            self.replica_path(server, meta["owner"], meta["file_name"])
        )

    # ---- metadata ---------------------------------------------------------

    def load_metadata(self):
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def mutate_metadata(self, fn):
        lock = FileLock("metadata", timeout=self.timeout, wait=10.0)
        if not lock.acquire():
            raise FSError("Metadata store is busy. Please retry later.")
        try:
            data = read_json(METADATA_FILE, {})
            if not isinstance(data, dict):
                data = {}
            result = fn(data)
            write_json_atomic(METADATA_FILE, data)
            return result
        finally:
            lock.release()

    def find_file(self, file_name, username):
        """Resolve a name: current user's file first, else another user's file."""
        meta_all = self.load_metadata()
        key = identifier(username, file_name)
        if key in meta_all:
            return key, meta_all[key]
        for other_key in sorted(meta_all):
            if meta_all[other_key].get("file_name") == file_name:
                return other_key, meta_all[other_key]
        return None, None

    # ---- replica I/O ------------------------------------------------------

    def write_replicas(self, owner, file_name, content):
        """Synchronously write the content to every available replica."""
        written = []
        for server in self.server_names:
            if not self.is_available(server):
                continue
            try:
                _write_text_atomic(self.replica_path(server, owner, file_name), content)
            except OSError:
                continue
            written.append(server)
        if not written:
            raise FSError("No storage server is available to store the file.")
        return written

    def _read_replica(self, server, owner, file_name):
        if not self.is_available(server):
            return None
        path = self.replica_path(server, owner, file_name)
        if not os.path.isfile(path):
            return None
        try:
            return _read_text(path)
        except OSError:
            return None

    def read_content(self, meta):
        """Read file content from the first healthy replica and recover the others.

        Returns (content, recovered_server_list).
        """
        owner, name = meta["owner"], meta["file_name"]
        content = None
        for server in self.server_names:
            content = self._read_replica(server, owner, name)
            if content is not None:
                break
        if content is None:
            raise FSError("File data is unavailable on all storage servers.")
        recovered = self.recover_missing(owner, name, content)
        return content, recovered

    def recover_missing(self, owner, file_name, content):
        """Rebuild missing or divergent replicas on available servers."""
        recovered = []
        for server in self.server_names:
            if not self.is_available(server):
                continue
            path = self.replica_path(server, owner, file_name)
            if os.path.isfile(path):
                try:
                    if _read_text(path) == content:
                        continue
                except OSError:
                    pass
            try:
                _write_text_atomic(path, content)
                recovered.append(server)
            except OSError:
                pass
        return recovered

    def remove_replicas(self, owner, file_name):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    # ---- reporting --------------------------------------------------------

    def replica_presence(self, meta):
        """Map server -> 'ok' | 'missing' | 'unavailable'."""
        result = {}
        for server in self.server_names:
            if not self.is_available(server):
                result[server] = "unavailable"
            elif self._replica_exists(server, meta):
                result[server] = "ok"
            else:
                result[server] = "missing"
        return result

    def locations(self, meta):
        """List the storage locations where replicas currently exist."""
        return [
            self.replica_label(server, meta["owner"], meta["file_name"])
            for server in self.server_names
            if self._replica_exists(server, meta)
        ]

    def integrity_check(self):
        """Verify all replicas, repair damaged ones and report the outcome."""
        reports = []
        meta_all = self.load_metadata()
        for key in sorted(meta_all):
            meta = meta_all[key]
            owner, name = meta["owner"], meta["file_name"]
            states, contents = {}, {}
            for server in self.server_names:
                if not self.is_available(server):
                    states[server] = "unavailable"
                    continue
                path = self.replica_path(server, owner, name)
                if not os.path.isfile(path):
                    states[server] = "missing"
                    continue
                try:
                    contents[server] = _read_text(path)
                    states[server] = "ok"
                except OSError:
                    states[server] = "missing"

            good = None
            if contents:
                good = collections.Counter(contents.values()).most_common(1)[0][0]
                for server, text in contents.items():
                    if text != good:
                        states[server] = "mismatch"

            if good is not None:
                for server in self.server_names:
                    if states[server] in ("missing", "mismatch"):
                        try:
                            _write_text_atomic(self.replica_path(server, owner, name), good)
                            states[server] = "repaired"
                        except OSError:
                            pass

            values = set(states.values())
            size_ok = good is None or len(good.encode("utf-8")) == int(meta.get("size", 0))
            if good is None:
                label = "DATA LOST"
            elif values <= {"ok"}:
                label = "CONSISTENT" if size_ok else "SIZE MISMATCH"
            elif "repaired" in values and values <= {"ok", "repaired"}:
                label = "REPAIRED"
            else:
                label = "DEGRADED"

            reports.append({
                "file": key,
                "owner": owner,
                "file_name": name,
                "replicas": states,
                "status": label,
            })
        return reports

    def server_status(self):
        meta_all = self.load_metadata()
        status = {}
        for server in self.server_names:
            available = self.is_available(server)
            count = 0
            if available:
                count = sum(1 for meta in meta_all.values() if self._replica_exists(server, meta))
            status[server] = {"available": available, "files": count}
        return status

    def file_distribution(self):
        meta_all = self.load_metadata()
        return {
            key: [s for s in self.server_names if self._replica_exists(s, meta)]
            for key, meta in sorted(meta_all.items())
        }
