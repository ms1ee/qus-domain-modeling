"""Replica storage, health monitoring, integrity checks and recovery."""

import hashlib
import os
import uuid

from distributed_fs.config import SERVER_NAMES, server_dir
from distributed_fs.errors import DFSError
from distributed_fs.logger import log_operation

REPLICA_OK = "ok"
REPLICA_MISSING = "missing"
REPLICA_CORRUPT = "corrupt"
REPLICA_SERVER_DOWN = "server_down"


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def replica_path(server, owner, file_id):
    return os.path.join(server_dir(server), owner, file_id)


def server_online(server):
    """Health check: the server directory exists and is accessible."""
    path = server_dir(server)
    return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)


def replica_present(server, owner, file_id):
    return os.path.isfile(replica_path(server, owner, file_id))


def write_atomic(path, data):
    """Write bytes to path atomically, creating parent directories."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, path)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def remove_replica(server, owner, file_id):
    path = replica_path(server, owner, file_id)
    if os.path.isfile(path):
        os.remove(path)


def inspect_replicas(meta):
    """Return the state of each replica: ok, missing, corrupt or server_down."""
    states = {}
    for server in meta["replicas"]:
        if not os.path.isdir(server_dir(server)):
            states[server] = REPLICA_SERVER_DOWN
            continue
        path = replica_path(server, meta["owner"], meta["file_id"])
        if not os.path.isfile(path):
            states[server] = REPLICA_MISSING
            continue
        try:
            data = read_bytes(path)
        except OSError:
            states[server] = REPLICA_SERVER_DOWN
            continue
        states[server] = REPLICA_OK if sha256_hex(data) == meta["checksum"] else REPLICA_CORRUPT
    return states


def ensure_replicas(meta):
    """Detect faulty replicas and restore them from a healthy copy.

    Returns (data, states_before, recovered_servers).
    Raises DFSError when no healthy copy exists.
    """
    states = inspect_replicas(meta)
    good = [s for s in meta["replicas"] if states.get(s) == REPLICA_OK]
    if not good:
        raise DFSError(f"No healthy replica available for '{meta['file_name']}'.", 500)

    source = good[0]
    data = read_bytes(replica_path(source, meta["owner"], meta["file_id"]))
    recovered = []
    for server, state in states.items():
        if state == REPLICA_OK:
            continue
        try:
            write_atomic(replica_path(server, meta["owner"], meta["file_id"]), data)
            recovered.append(server)
            log_operation(
                "system",
                "RECOVER_REPLICA",
                meta["file_name"],
                "SUCCESS",
                f"restored replica on {server} from {source} (was {state})",
            )
        except OSError as exc:
            log_operation(
                "system",
                "RECOVER_REPLICA",
                meta["file_name"],
                "FAILED",
                f"could not restore replica on {server}: {exc}",
            )
    return data, states, recovered


__all__ = [
    "SERVER_NAMES",
    "REPLICA_OK",
    "REPLICA_MISSING",
    "REPLICA_CORRUPT",
    "REPLICA_SERVER_DOWN",
    "sha256_hex",
    "replica_path",
    "server_online",
    "replica_present",
    "write_atomic",
    "remove_replica",
    "inspect_replicas",
    "ensure_replicas",
]
