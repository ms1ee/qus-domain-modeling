"""Storage server access: replica placement, verification and recovery.

Every file is stored as a replica on each storage server under
servers/<server>/<owner>/<owner>_<name>. Metadata (owner, size, checksum,
replica list) is kept in servers/metadata.json.
"""
import hashlib
import os
import uuid

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import METADATA_FILE, SERVERS_DIR, SERVER_NAMES
from distributed_fs.protocol import FSError


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def server_root(server):
    return os.path.join(SERVERS_DIR, server)


def replica_path(server, owner, file_id):
    return os.path.join(SERVERS_DIR, server, owner, file_id)


def server_healthy(server):
    """Health check: the storage server directory exists and is accessible."""
    root = server_root(server)
    return os.path.isdir(root) and os.access(root, os.W_OK | os.X_OK)


def load_metadata():
    data = read_json(METADATA_FILE, {})
    return data if isinstance(data, dict) else {}


def save_metadata(metadata):
    write_json(METADATA_FILE, metadata)


def _atomic_write(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = os.path.join(directory, f".{os.path.basename(path)}.{uuid.uuid4().hex}.tmp")
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


def write_replicas(owner, file_id, data):
    """Synchronously write the content to every storage server.

    Returns the list of replica servers. Raises FSError if no server accepted it.
    """
    successes = 0
    for server in SERVER_NAMES:
        try:
            _atomic_write(replica_path(server, owner, file_id), data)
            successes += 1
        except OSError:
            continue
    if successes == 0:
        raise FSError("No storage server is available.")
    return list(SERVER_NAMES)


def remove_replicas(file_id, owner):
    for server in SERVER_NAMES:
        path = replica_path(server, owner, file_id)
        try:
            if os.path.isfile(path):
                os.remove(path)
        except OSError:
            pass


def _check_replica(file_id, entry, server):
    """Return (status, data) where status is OK, MISSING, CORRUPTED or UNAVAILABLE."""
    if not os.path.isdir(server_root(server)):
        return "UNAVAILABLE", None
    path = replica_path(server, entry["owner"], file_id)
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except FileNotFoundError:
        return "MISSING", None
    except OSError:
        return "UNAVAILABLE", None
    if sha256_hex(data) != entry.get("checksum"):
        return "CORRUPTED", None
    return "OK", data


def inspect(file_id, entry):
    """Return {server: (status, data)} for every replica of the file."""
    return {server: _check_replica(file_id, entry, server) for server in entry["replicas"]}


def replica_statuses(file_id, entry):
    return {server: status for server, (status, _) in inspect(file_id, entry).items()}


def read_valid(file_id, entry):
    """Return (content_bytes_or_None, needs_repair)."""
    results = inspect(file_id, entry)
    good = next((data for status, data in results.values() if status == "OK"), None)
    needs_repair = any(status != "OK" for status, _ in results.values())
    return good, needs_repair


def repair(file_id, entry):
    """Recreate bad replicas from a valid copy. Returns the list of repaired servers.

    Callers must hold the file lock.
    """
    results = inspect(file_id, entry)
    good = next((data for status, data in results.values() if status == "OK"), None)
    if good is None:
        return []
    repaired = []
    for server, (status, _) in results.items():
        if status != "OK":
            try:
                _atomic_write(replica_path(server, entry["owner"], file_id), good)
                repaired.append(server)
            except OSError:
                pass
    return repaired


def file_distribution(file_id, entry):
    """Servers that currently hold a readable replica file on disk."""
    return [
        server for server in entry["replicas"]
        if os.path.isfile(replica_path(server, entry["owner"], file_id))
    ]
