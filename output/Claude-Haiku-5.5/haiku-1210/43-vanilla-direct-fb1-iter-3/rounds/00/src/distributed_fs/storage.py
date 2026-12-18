"""Storage servers: replica placement, checksums, health checks and recovery."""

import hashlib
import os

from distributed_fs.config import load_system, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.paths import METADATA_FILE, SERVERS_DIR


def storage_servers():
    """Configured storage server names, in order."""
    return list(load_system()["storage_servers"])


def server_path(name):
    return os.path.join(SERVERS_DIR, name)


def is_available(name):
    """Health check: the server directory must exist and be accessible."""
    path = server_path(name)
    return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)


def replica_file(name, owner, key):
    """Replica location: servers/<server>/<owner>/<owner>_<file>."""
    return os.path.join(server_path(name), owner, key)


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def _read_bytes(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


def _write_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


def load_metadata():
    data = read_json(METADATA_FILE, {})
    return data if isinstance(data, dict) else {}


def update_metadata(mutator):
    """Apply mutator(meta) under the metadata lock and persist the result."""
    with FileLock("metadata", timeout=5.0):
        meta = load_metadata()
        result = mutator(meta)
        write_json(METADATA_FILE, meta)
    return result


def write_replicas(key, owner, data):
    """Synchronously write data to every available storage server."""
    written = []
    for name in storage_servers():
        if not is_available(name):
            continue
        try:
            _write_atomic(replica_file(name, owner, key), data)
            written.append(name)
        except OSError:
            continue
    if not written:
        raise FSError("No storage server is available.")
    return written


def read_valid_copy(key, entry):
    """Return the content of the first replica matching the recorded checksum."""
    for name in storage_servers():
        if not is_available(name):
            continue
        data = _read_bytes(replica_file(name, entry["owner"], key))
        if data is not None and checksum(data) == entry.get("checksum"):
            return data
    raise FSError("No valid replica is available.")


def inspect_replicas(key, entry):
    """Return ({server: status}, good_content_or_None).

    Status is one of: ok, missing, corrupt, unavailable.
    """
    statuses = {}
    good = None
    for name in storage_servers():
        if not is_available(name):
            statuses[name] = "unavailable"
            continue
        data = _read_bytes(replica_file(name, entry["owner"], key))
        if data is None:
            statuses[name] = "missing"
        elif checksum(data) != entry.get("checksum"):
            statuses[name] = "corrupt"
        else:
            statuses[name] = "ok"
            if good is None:
                good = data
    return statuses, good


def repair_replicas(key, entry):
    """Recover missing or corrupt replicas from a valid copy.

    Returns {"statuses": {...}, "recovered": [...], "valid": bool}.
    """
    statuses, good = inspect_replicas(key, entry)
    recovered = []
    if good is not None:
        for name, status in list(statuses.items()):
            if status in ("missing", "corrupt"):
                try:
                    _write_atomic(replica_file(name, entry["owner"], key), good)
                    statuses[name] = "recovered"
                    recovered.append(name)
                except OSError:
                    pass
    return {"statuses": statuses, "recovered": recovered, "valid": good is not None}


def delete_replicas(key, owner):
    for name in storage_servers():
        if not is_available(name):
            continue
        path = replica_file(name, owner, key)
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass


def replica_locations(key, owner):
    """Servers that currently hold a copy of the file."""
    return [
        name
        for name in storage_servers()
        if is_available(name) and os.path.isfile(replica_file(name, owner, key))
    ]
