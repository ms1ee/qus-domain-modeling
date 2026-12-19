"""Storage servers, replica placement, health monitoring, recovery and integrity."""
import hashlib
import os

from distributed_fs.errors import StorageUnavailableError
from distributed_fs.paths import server_dir

HEALTHY = "healthy"
UNAVAILABLE = "unavailable"


def make_file_id(owner, name):
    """File identifier in the form {owner_id}_{file_name}."""
    return f"{owner}_{name}"


def file_name_of(owner, file_id):
    """Recover the file name from a file identifier."""
    prefix = f"{owner}_"
    return file_id[len(prefix):] if file_id.startswith(prefix) else file_id


def _atomic_write(path, content):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = os.path.join(directory, f".{os.path.basename(path)}.{os.getpid()}.tmp")
    with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
    os.replace(tmp_path, path)


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError):
        return None


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StorageServer:
    """One storage server directory."""

    def __init__(self, server_id):
        self.server_id = server_id
        self.directory = server_dir(server_id)

    def health_check(self):
        """Return HEALTHY if the directory is accessible, otherwise UNAVAILABLE."""
        if os.path.isdir(self.directory) and os.access(self.directory, os.R_OK | os.W_OK):
            return HEALTHY
        return UNAVAILABLE

    def owner_dir(self, owner):
        return os.path.join(self.directory, owner)

    def replica_path(self, owner, file_id):
        return os.path.join(self.directory, owner, file_id)


class ReplicaManager:
    """Keeps two replicas of every file on different storage servers."""

    def __init__(self, server_ids):
        self.servers = [StorageServer(sid) for sid in server_ids]

    def health_report(self):
        return {server.server_id: server.health_check() for server in self.servers}

    def exists(self, owner, file_id):
        return any(os.path.isfile(s.replica_path(owner, file_id)) for s in self.servers)

    def write(self, owner, file_id, content):
        """Synchronously write the content to every reachable storage server."""
        written = []
        for server in self.servers:
            try:
                _atomic_write(server.replica_path(owner, file_id), content)
                written.append(server.server_id)
            except OSError:
                continue
        if not written:
            raise StorageUnavailableError("No storage server is available.")
        return written

    def read(self, owner, file_id):
        """Return the content from the first readable replica, or None."""
        for server in self.servers:
            path = server.replica_path(owner, file_id)
            if os.path.isfile(path):
                content = _read_text(path)
                if content is not None:
                    return content
        return None

    def delete(self, owner, file_id):
        for server in self.servers:
            try:
                os.remove(server.replica_path(owner, file_id))
            except OSError:
                pass

    def recover(self, owner, file_id):
        """Restore missing or unavailable replicas from a healthy copy.

        Returns the list of server ids that were repaired.
        """
        paths = [(s, s.replica_path(owner, file_id)) for s in self.servers]
        if all(os.path.isfile(path) for _, path in paths):
            return []
        content = None
        for _, path in paths:
            if os.path.isfile(path):
                content = _read_text(path)
                if content is not None:
                    break
        if content is None:
            return []
        recovered = []
        for server, path in paths:
            if not os.path.isfile(path):
                try:
                    _atomic_write(path, content)
                    recovered.append(server.server_id)
                except OSError:
                    continue
        return recovered

    def consistency(self, owner, file_id):
        """Return the state of every replica: ok, missing or unavailable."""
        result = []
        for server in self.servers:
            path = server.replica_path(owner, file_id)
            state, digest = "ok", None
            if server.health_check() != HEALTHY:
                state = "unavailable"
            elif not os.path.isfile(path):
                state = "missing"
            else:
                content = _read_text(path)
                if content is None:
                    state = "missing"
                else:
                    digest = _digest(content)
            result.append({"server": server.server_id, "state": state, "digest": digest})
        return result

    def list_owners(self):
        """Return the user directories found on healthy storage servers."""
        owners = set()
        for server in self.servers:
            if server.health_check() != HEALTHY:
                continue
            for entry in os.listdir(server.directory):
                if entry.startswith("."):
                    continue
                if os.path.isdir(os.path.join(server.directory, entry)):
                    owners.add(entry)
        return sorted(owners)

    def list_replicas(self, owner):
        """Return {file_id: {"servers": [...], "size": n}} for one owner."""
        found = {}
        for server in self.servers:
            udir = server.owner_dir(owner)
            if server.health_check() != HEALTHY or not os.path.isdir(udir):
                continue
            for name in os.listdir(udir):
                if name.startswith("."):
                    continue
                path = os.path.join(udir, name)
                if not os.path.isfile(path):
                    continue
                entry = found.setdefault(name, {"servers": [], "size": 0})
                entry["servers"].append(server.server_id)
                entry["size"] = max(entry["size"], os.path.getsize(path))
        for entry in found.values():
            entry["servers"].sort()
        return found
