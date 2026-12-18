"""Storage server layer: replicated file storage with health checks and recovery."""
import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.paths import SERVERS_DIR
from distributed_fs.settings import load_system_config


def server_names():
    """Return the configured storage server names."""
    return list(load_system_config()["storage_servers"])


def _server_root(server):
    return os.path.join(SERVERS_DIR, server)


def _owner_dir(server, owner):
    return os.path.join(SERVERS_DIR, server, owner)


def replica_path(server, owner, file_id):
    """Return the path of a file's replica on a storage server."""
    return os.path.join(SERVERS_DIR, server, owner, file_id)


def is_healthy(server):
    """A storage server is healthy when its directory exists and is accessible."""
    root = _server_root(server)
    return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)


def _ensure_server(server):
    """Recreate a missing server directory (recovery) and report health."""
    try:
        os.makedirs(_server_root(server), exist_ok=True)
    except OSError:
        return False
    return is_healthy(server)


def _write_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def file_exists(owner, file_id):
    """Return True if at least one healthy replica of the file exists."""
    for server in server_names():
        if is_healthy(server) and os.path.isfile(replica_path(server, owner, file_id)):
            return True
    return False


def replica_status(owner, file_id):
    """Return the per-server replica state without reading file contents."""
    status = {}
    for server in server_names():
        if not is_healthy(server):
            status[server] = "UNAVAILABLE"
        elif os.path.isfile(replica_path(server, owner, file_id)):
            status[server] = "OK"
        else:
            status[server] = "MISSING"
    return status


def inspect(owner, file_id):
    """Read-only inspection. Returns (status dict, contents dict of readable replicas)."""
    status, contents = {}, {}
    for server in server_names():
        path = replica_path(server, owner, file_id)
        if not is_healthy(server):
            status[server] = "UNAVAILABLE"
            continue
        if not os.path.isfile(path):
            status[server] = "MISSING"
            continue
        try:
            with open(path, "rb") as handle:
                contents[server] = handle.read()
            status[server] = "OK"
        except OSError:
            status[server] = "CORRUPT"
    return status, contents


def repair(owner, file_id, status, contents):
    """Restore unavailable or missing replicas from a good copy. Mutates status."""
    if not contents or len({_digest(v) for v in contents.values()}) != 1:
        return []
    good = next(iter(contents.values()))
    repaired = []
    for server, state in list(status.items()):
        if state in ("MISSING", "UNAVAILABLE", "CORRUPT"):
            if not _ensure_server(server):
                continue
            try:
                _write_atomic(replica_path(server, owner, file_id), good)
            except OSError:
                continue
            status[server] = "RECOVERED"
            repaired.append(server)
    return repaired


def is_consistent(status, contents):
    """True when all replicas are present and identical."""
    if not contents or len({_digest(v) for v in contents.values()}) != 1:
        return False
    return all(state in ("OK", "RECOVERED") for state in status.values())


def verify_file(owner, file_id):
    """Check existence and content of every replica, repairing where possible."""
    status, contents = inspect(owner, file_id)
    repaired = repair(owner, file_id, status, contents)
    consistent = is_consistent(status, contents)
    return {"status": status, "consistent": consistent, "repaired": repaired}


def write_replicas(owner, file_id, data):
    """Synchronously write the file to every available storage server."""
    written = []
    for server in server_names():
        if not _ensure_server(server):
            continue
        try:
            _write_atomic(replica_path(server, owner, file_id), data)
        except OSError:
            continue
        written.append(server)
    if not written:
        raise FSError("No storage server is available.")
    return written


def delete_replicas(owner, file_id):
    """Remove all replicas of a file."""
    removed = False
    for server in server_names():
        path = replica_path(server, owner, file_id)
        try:
            if os.path.isfile(path):
                os.remove(path)
                removed = True
        except OSError:
            pass
    return removed


def list_owners():
    """Return all owner (user) directories present on storage servers."""
    owners = set()
    for server in server_names():
        root = _server_root(server)
        if not os.path.isdir(root):
            continue
        for name in os.listdir(root):
            if os.path.isdir(os.path.join(root, name)):
                owners.add(name)
    return sorted(owners)


def list_owner_files(owner):
    """Return the file identifiers stored for an owner across all servers."""
    files = set()
    prefix = owner + "_"
    for server in server_names():
        directory = _owner_dir(server, owner)
        if not os.path.isdir(directory):
            continue
        for name in os.listdir(directory):
            if name.startswith(prefix) and not name.endswith(".tmp"):
                if os.path.isfile(os.path.join(directory, name)):
                    files.add(name)
    return sorted(files)


def file_size(owner, file_id):
    """Return the size of the first available replica, or 0."""
    for server in server_names():
        path = replica_path(server, owner, file_id)
        if os.path.isfile(path):
            try:
                return os.path.getsize(path)
            except OSError:
                pass
    return 0
