"""Storage servers: replicated file storage, health checks and recovery."""
import os

from distributed_fs.errors import FSError
from distributed_fs.paths import SERVER_NAMES, server_dir

TMP_SUFFIX = ".tmp"


def make_identifier(owner, name):
    """Unique file identifier of the form {owner_id}_{file_name}."""
    return f"{owner}_{name}"


def replica_path(server, owner, name):
    """Path of a file replica on a storage server."""
    return os.path.join(server_dir(server), owner, make_identifier(owner, name))


def is_server_healthy(server):
    """A storage server is healthy when its directory is accessible."""
    path = server_dir(server)
    return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK | os.X_OK)


def healthy_servers():
    return [s for s in SERVER_NAMES if is_server_healthy(s)]


def server_status():
    return {s: ("online" if is_server_healthy(s) else "offline") for s in SERVER_NAMES}


def _owner_dirs(server):
    base = server_dir(server)
    try:
        entries = sorted(os.listdir(base))
    except OSError:
        return []
    return [e for e in entries if os.path.isdir(os.path.join(base, e))]


def _replica_names(server):
    """Return (owner, file_name) pairs stored on a healthy server."""
    if not is_server_healthy(server):
        return []
    pairs = []
    for owner in _owner_dirs(server):
        directory = os.path.join(server_dir(server), owner)
        try:
            names = os.listdir(directory)
        except OSError:
            continue
        prefix = owner + "_"
        for entry in names:
            if entry.endswith(TMP_SUFFIX) or not entry.startswith(prefix):
                continue
            if len(entry) == len(prefix):
                continue
            if os.path.isfile(os.path.join(directory, entry)):
                pairs.append((owner, entry[len(prefix):]))
    return pairs


def files_on_server(server):
    """Return identifiers of all replicas stored on a server."""
    return [make_identifier(o, n) for o, n in _replica_names(server)]


def list_all_files():
    """Return the set of (owner, file_name) pairs present on any server."""
    found = set()
    for server in SERVER_NAMES:
        found.update(_replica_names(server))
    return found


def replica_states(owner, name):
    """Map each server to present / missing / offline for one file."""
    states = {}
    for server in SERVER_NAMES:
        if not is_server_healthy(server):
            states[server] = "offline"
        elif os.path.isfile(replica_path(server, owner, name)):
            states[server] = "present"
        else:
            states[server] = "missing"
    return states


def exists(owner, name):
    return any(state == "present" for state in replica_states(owner, name).values())


def find_owner(name, username):
    """Resolve a file name: the user's own file first, else another user's."""
    if exists(username, name):
        return username
    owners = sorted({o for o, n in list_all_files() if n == name and o != username})
    return owners[0] if owners else None


def latest_mtime(owner, name):
    """Return the most recent modification time of the file's replicas."""
    times = []
    for server in SERVER_NAMES:
        path = replica_path(server, owner, name)
        if is_server_healthy(server) and os.path.isfile(path):
            try:
                times.append(os.path.getmtime(path))
            except OSError:
                pass
    return max(times) if times else None


def _write_file(path, content):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}{TMP_SUFFIX}"
    with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
    os.replace(tmp_path, path)


def _read_file(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def write_replicas(owner, name, content):
    """Synchronously write the content to every healthy storage server."""
    written = []
    for server in healthy_servers():
        try:
            _write_file(replica_path(server, owner, name), content)
            written.append(server)
        except OSError:
            continue
    if not written:
        raise FSError("No storage server is available.")
    return written


def synchronize_replicas(owner, name, content):
    """Make every healthy replica equal to content; return repaired servers."""
    repaired = []
    for server in healthy_servers():
        path = replica_path(server, owner, name)
        current = None
        if os.path.isfile(path):
            try:
                current = _read_file(path)
            except OSError:
                current = None
        if current != content:
            try:
                _write_file(path, content)
                repaired.append(server)
            except OSError:
                continue
    return repaired


def read_content(owner, name):
    """Read a file from the first available replica and repair the others."""
    available = {}
    for server in SERVER_NAMES:
        path = replica_path(server, owner, name)
        if is_server_healthy(server) and os.path.isfile(path):
            try:
                available[server] = _read_file(path)
            except OSError:
                continue
    if not available:
        raise FSError("File data is unavailable on all storage servers.")
    primary = next(iter(available.values()))
    synchronize_replicas(owner, name, primary)
    return primary


def delete_replicas(owner, name):
    """Remove all replicas of a file from reachable servers."""
    for server in SERVER_NAMES:
        path = replica_path(server, owner, name)
        if is_server_healthy(server) and os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass


def integrity_check(owner, name):
    """Check existence and content consistency of all replicas of a file."""
    states = {}
    contents = {}
    for server in SERVER_NAMES:
        path = replica_path(server, owner, name)
        if not is_server_healthy(server):
            states[server] = "offline"
            continue
        if not os.path.isfile(path):
            states[server] = "missing"
            continue
        try:
            contents[server] = _read_file(path)
            states[server] = "present"
        except OSError:
            states[server] = "unreadable"

    if not contents:
        return {"status": "LOST", "replicas": states, "repaired": []}
    if len(set(contents.values())) > 1:
        return {"status": "MISMATCH", "replicas": states, "repaired": []}

    content = next(iter(contents.values()))
    repaired = []
    if any(state != "present" for state in states.values()):
        repaired = synchronize_replicas(owner, name, content)
        for server in repaired:
            states[server] = "repaired"

    remaining = [s for s, v in states.items() if v not in ("present", "repaired")]
    if remaining:
        status = "DEGRADED"
    elif repaired:
        status = "RECOVERED"
    else:
        status = "CONSISTENT"
    return {"status": status, "replicas": states, "repaired": repaired}
