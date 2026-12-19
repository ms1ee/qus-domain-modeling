"""Storage servers, replicas, checksums and metadata.

Each file is stored on every storage server:
    servers/<server>/<owner>/<owner>_<name>
Metadata is kept in servers/metadata.json.
"""

import hashlib
import os
import time

from distributed_fs.errors import FSError
from distributed_fs.paths import METADATA_FILE, SERVER_NAMES, SERVERS_DIR, atomic_write_bytes, read_json, write_json


def load_metadata():
    data = read_json(METADATA_FILE, {})
    return data if isinstance(data, dict) else {}


def save_metadata(metadata):
    write_json(METADATA_FILE, metadata)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def timestamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def server_root(server):
    return os.path.join(SERVERS_DIR, server)


def owner_dir(server, owner):
    return os.path.join(SERVERS_DIR, server, owner)


def replica_path(server, owner, file_id):
    return os.path.join(owner_dir(server, owner), file_id)


def is_server_healthy(server):
    """Health check: the storage directory exists and is accessible."""
    root = server_root(server)
    return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK | os.X_OK)


def locate_file(file_id, owner):
    """Return the storage servers that currently hold a readable replica."""
    return [server for server in SERVER_NAMES if os.path.isfile(replica_path(server, owner, file_id))]


def _write_replica(server, owner, file_id, data):
    os.makedirs(server_root(server), exist_ok=True)
    os.makedirs(owner_dir(server, owner), exist_ok=True)
    atomic_write_bytes(replica_path(server, owner, file_id), data)


def write_replicas(file_id, owner, data):
    """Synchronously write *data* to every storage server. Returns (written, failed)."""
    written = []
    failed = []
    for server in SERVER_NAMES:
        try:
            _write_replica(server, owner, file_id, data)
            written.append(server)
        except OSError:
            failed.append(server)
    if not written:
        raise FSError("No storage server available. Write failed.")
    return written, failed


def delete_replicas(file_id, owner):
    for server in SERVER_NAMES:
        try:
            os.remove(replica_path(server, owner, file_id))
        except OSError:
            pass


def inspect_replicas(file_id, owner, checksum):
    """Check every replica. Returns (good_bytes_or_None, statuses).

    Status values: ok, missing, corrupt, unavailable.
    """
    statuses = {}
    good = None
    for server in SERVER_NAMES:
        if not is_server_healthy(server):
            statuses[server] = "unavailable"
            continue
        path = replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            statuses[server] = "missing"
            continue
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            statuses[server] = "unavailable"
            continue
        if sha256_bytes(data) == checksum:
            statuses[server] = "ok"
            if good is None:
                good = data
        else:
            statuses[server] = "corrupt"
    return good, statuses


def repair_replicas(file_id, owner, checksum):
    """Recover bad replicas from a good copy. Returns (good_bytes_or_None, statuses)."""
    good, statuses = inspect_replicas(file_id, owner, checksum)
    if good is None:
        return None, statuses
    for server in list(statuses):
        if statuses[server] != "ok":
            try:
                _write_replica(server, owner, file_id, good)
                statuses[server] = "recovered"
            except OSError:
                statuses[server] = "unavailable"
    return good, statuses
