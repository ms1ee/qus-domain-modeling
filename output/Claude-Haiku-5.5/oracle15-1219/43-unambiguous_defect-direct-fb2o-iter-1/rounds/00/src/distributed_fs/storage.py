"""File index, replicated storage on the storage servers, checksums and recovery.

Every file is stored as two replicas:
  servers/server1/<owner>/<owner>_<name>
  servers/server2/<owner>/<owner>_<name>
"""
import hashlib
import os
import tempfile
import time

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json
from distributed_fs.locking import update_json_locked
from distributed_fs.logger import log_operation
from distributed_fs.paths import FILE_INDEX_FILE, SERVER_NAMES, SERVERS_DIR

INDEX_RESOURCE = "index_lock"


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def file_id(owner, name):
    """Unique file identifier: {owner_id}_{file_name}."""
    return f"{owner}_{name}"


# ---------------------------------------------------------------- file index

def load_index():
    return read_json(FILE_INDEX_FILE, {})


def get_entry(fid):
    return load_index().get(fid)


def resolve(username, name):
    """Find a file by name: the user's own file first, otherwise another user's file."""
    index = load_index()
    own = file_id(username, name)
    if own in index:
        return own, index[own]
    for fid in sorted(index):
        if index[fid].get("name") == name:
            return fid, index[fid]
    return None


def add_entry(fid, entry):
    def mutate(data):
        data[fid] = entry

    update_json_locked(INDEX_RESOURCE, FILE_INDEX_FILE, {}, mutate)


def update_entry(fid, changes):
    def mutate(data):
        if fid in data:
            data[fid].update(changes)

    update_json_locked(INDEX_RESOURCE, FILE_INDEX_FILE, {}, mutate)


def remove_entry(fid):
    def mutate(data):
        data.pop(fid, None)

    update_json_locked(INDEX_RESOURCE, FILE_INDEX_FILE, {}, mutate)


# ------------------------------------------------------------------ replicas

def server_root(server):
    return os.path.join(SERVERS_DIR, server)


def server_available(server):
    """Health check: the storage server directory exists and is accessible."""
    root = server_root(server)
    return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)


def replica_path(server, owner, name):
    return os.path.join(server_root(server), owner, file_id(owner, name))


def replica_exists(server, owner, name):
    return server_available(server) and os.path.isfile(replica_path(server, owner, name))


def read_replica(server, owner, name):
    """Return the replica text, or None if it cannot be read."""
    if not replica_exists(server, owner, name):
        return None
    try:
        with open(replica_path(server, owner, name), "r", encoding="utf-8", newline="") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError):
        return None


def replica_state(server, owner, name, checksum):
    """One of: unavailable, missing, corrupted, consistent."""
    if not server_available(server):
        return "unavailable"
    if not os.path.isfile(replica_path(server, owner, name)):
        return "missing"
    text = read_replica(server, owner, name)
    if text is None:
        return "corrupted"
    return "consistent" if sha256_text(text) == checksum else "corrupted"


def _atomic_write(path, text):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def write_copies(owner, name, content, servers):
    """Synchronously write content to every available replica server.

    Returns the list of servers written. Raises FSError if none is available.
    """
    written = []
    for server in servers:
        if not server_available(server):
            continue
        _atomic_write(replica_path(server, owner, name), content)
        written.append(server)
    if not written:
        raise FSError("No storage server is available.")
    return written


def remove_copies(owner, name, servers):
    for server in servers:
        if server_available(server):
            try:
                os.remove(replica_path(server, owner, name))
            except OSError:
                pass


def scan_and_repair(fid, entry):
    """Check every replica and restore bad ones from a valid copy.

    Returns (good_text_or_None, states_dict, repaired_servers_list).
    """
    started = time.monotonic()
    owner, name, checksum = entry["owner"], entry["name"], entry["checksum"]
    replicas = list(entry.get("replicas", SERVER_NAMES))
    states = {s: replica_state(s, owner, name, checksum) for s in replicas}

    good = None
    for server in replicas:
        if states[server] == "consistent":
            good = read_replica(server, owner, name)
            if good is not None:
                break

    repaired = []
    if good is not None:
        for server in replicas:
            if states[server] != "consistent" and server_available(server):
                try:
                    _atomic_write(replica_path(server, owner, name), good)
                    repaired.append(server)
                    states[server] = "repaired"
                except OSError:
                    pass

    if repaired:
        elapsed = time.monotonic() - started
        log_operation("system", "RECOVERY", fid, "RECOVERED",
                      f"restored={','.join(repaired)} elapsed={elapsed:.3f}s")
    return good, states, repaired


def read_valid_copy(fid, entry):
    """Return the file content from a valid replica, recovering damaged replicas."""
    good, _states, _repaired = scan_and_repair(fid, entry)
    if good is None:
        raise FSError("File data is unavailable: no valid replica exists.")
    return good


def integrity_report(fid, entry):
    """Integrity check of one file; repairs damaged replicas when possible."""
    good, states, repaired = scan_and_repair(fid, entry)
    if good is None:
        status = "unrecoverable"
    elif repaired:
        status = "repaired"
    elif all(value == "consistent" for value in states.values()):
        status = "consistent"
    else:
        status = "degraded"
    return {
        "file_id": fid,
        "name": entry["name"],
        "owner": entry["owner"],
        "status": status,
        "replicas": states,
        "repaired": repaired,
    }
