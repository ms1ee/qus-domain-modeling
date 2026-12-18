"""Storage server access, metadata handling, replication and recovery helpers."""
import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.settings import (
    METADATA_FILE,
    SERVER_NAMES,
    SERVERS_DIR,
    load_json,
    save_json,
)


def validate_file_name(file_name):
    if (not file_name or file_name in (".", "..") or "/" in file_name
            or "\\" in file_name or file_name != file_name.strip()
            or len(file_name) > 255):
        raise FSError("Invalid file name.")


def content_size(text):
    return len(text.encode("utf-8"))


def content_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def server_path(server):
    return os.path.join(SERVERS_DIR, server)


def server_status(server):
    """Health check: a storage server is online when its directory is accessible."""
    path = server_path(server)
    if os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK):
        return "online"
    return "offline"


def replica_path(server, owner, file_id):
    return os.path.join(SERVERS_DIR, server, owner, file_id)


def replica_exists(server, owner, file_id):
    return server_status(server) == "online" and os.path.isfile(replica_path(server, owner, file_id))


def read_replica(server, owner, file_id):
    if server_status(server) != "online":
        return None
    try:
        with open(replica_path(server, owner, file_id), "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError):
        return None


def write_replica(server, owner, file_id, content):
    if server_status(server) != "online":
        return False
    path = replica_path(server, owner, file_id)
    try:
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        tmp_path = os.path.join(directory, f".{file_id}.tmp")
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)
        return True
    except OSError:
        return False


def remove_replicas(owner, file_id):
    for server in SERVER_NAMES:
        path = replica_path(server, owner, file_id)
        try:
            if os.path.isfile(path):
                os.remove(path)
        except OSError:
            pass


def store_replicas(owner, file_id, content):
    """Synchronously write the content to every online storage server. Returns the written servers."""
    written = [server for server in SERVER_NAMES if write_replica(server, owner, file_id, content)]
    if not written:
        raise FSError("No storage server available.")
    return written


def inspect_replicas(owner, file_id, expected_hash):
    """Return (states, good_content). states maps server -> ok/missing/corrupt/offline."""
    states = {}
    good = None
    for server in SERVER_NAMES:
        if server_status(server) != "online":
            states[server] = "offline"
            continue
        content = read_replica(server, owner, file_id)
        if content is None:
            states[server] = "missing"
        elif expected_hash is not None and content_hash(content) != expected_hash:
            states[server] = "corrupt"
        else:
            states[server] = "ok"
            if good is None:
                good = content
    return states, good


def recover_replicas(owner, file_id, states, good):
    """Rewrite missing or corrupt replicas from a good copy. Returns recovered servers."""
    recovered = []
    if good is None:
        return recovered
    for server, state in states.items():
        if state in ("missing", "corrupt"):
            if write_replica(server, owner, file_id, good):
                states[server] = "recovered"
                recovered.append(server)
    return recovered


def load_metadata():
    data = load_json(METADATA_FILE, {})
    return data if isinstance(data, dict) else {}


def save_metadata(meta):
    save_json(METADATA_FILE, meta)


def find_file(meta, requester, file_name):
    """Resolve a file name: the requester's own file first, otherwise another user's file."""
    own_id = f"{requester}_{file_name}"
    info = meta.get(own_id)
    if info and info.get("owner") == requester:
        return own_id
    matches = sorted(fid for fid, item in meta.items() if item.get("name") == file_name)
    return matches[0] if matches else None
