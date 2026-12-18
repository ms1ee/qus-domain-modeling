"""Replicated storage on the storage server directories.

Each file is stored on every storage server at servers/<server>/<owner>/<owner>_<name>.
File metadata (owner, checksum, replica list) is kept in servers/index.json.
"""
import hashlib
import os

from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.oplog import log_operation
from distributed_fs.paths import INDEX_FILE, SERVER_NAMES, server_dir


def make_file_id(owner, file_name):
    return f"{owner}_{file_name}"


def load_index():
    data = read_json(INDEX_FILE, {})
    return data if isinstance(data, dict) else {}


def update_index(mutator):
    """Apply mutator(index) under the index lock and persist the result."""
    with FileLock("index"):
        index = load_index()
        result = mutator(index)
        write_json(INDEX_FILE, index)
        return result


def server_available(name):
    path = server_dir(name)
    return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)


def replica_path(server, owner, file_id):
    return os.path.join(server_dir(server), owner, file_id)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def write_atomic(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as f:
        f.write(data)
    os.replace(tmp_path, path)


def write_replicas(file_id, owner, data, servers):
    """Synchronously write data to every available server. Returns written server names."""
    written = []
    for server in servers:
        if not server_available(server):
            continue
        try:
            write_atomic(replica_path(server, owner, file_id), data)
            written.append(server)
        except OSError:
            pass
    return written


def inspect(file_id, entry):
    """Return {server: state} with state in ok, missing, corrupt, unavailable."""
    states = {}
    owner = entry["owner"]
    for server in entry.get("replicas", SERVER_NAMES):
        if not server_available(server):
            states[server] = "unavailable"
            continue
        path = replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            states[server] = "missing"
            continue
        try:
            data = read_bytes(path)
        except OSError:
            states[server] = "missing"
            continue
        states[server] = "ok" if sha256_bytes(data) == entry.get("sha256") else "corrupt"
    return states


def heal(file_id, entry):
    """Recover missing or corrupt replicas from an intact copy.

    Returns (data or None, recovered server list, states before recovery).
    """
    states = inspect(file_id, entry)
    owner = entry["owner"]
    good = [s for s, st in states.items() if st == "ok"]
    if not good:
        return None, [], states
    try:
        data = read_bytes(replica_path(good[0], owner, file_id))
    except OSError:
        return None, [], states
    recovered = []
    for server, state in states.items():
        if state in ("missing", "corrupt"):
            try:
                write_atomic(replica_path(server, owner, file_id), data)
                recovered.append(server)
                log_operation("system", "RECOVER_REPLICA", file_id, "success",
                              {"server": server, "source": good[0]})
            except OSError:
                pass
    return data, recovered, states


def remove_replicas(file_id, entry):
    for server in entry.get("replicas", []):
        try:
            os.remove(replica_path(server, entry["owner"], file_id))
        except OSError:
            pass


def locations(file_id, entry):
    return [s for s in entry.get("replicas", [])
            if os.path.isfile(replica_path(s, entry["owner"], file_id))]
