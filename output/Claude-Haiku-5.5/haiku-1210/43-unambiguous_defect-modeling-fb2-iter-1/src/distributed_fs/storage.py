"""Replicated storage on servers/server{id}/{owner}/ with health checks and recovery."""

import hashlib
import os

from distributed_fs import config
from distributed_fs.filelock import ResourceLock
from distributed_fs.protocol import FSError, STATUS_BUSY

ONLINE = "ONLINE"
OFFLINE = "OFFLINE"
REPLICA_OK = "OK"
REPLICA_MISSING = "MISSING"
REPLICA_UNAVAILABLE = "UNAVAILABLE"

_INVALID_CHARS = set('/\\:*?"<>|')


def validate_file_name(file_name):
    if (not file_name or file_name.startswith(".") or len(file_name) > 200
            or any(ch in _INVALID_CHARS for ch in file_name)):
        raise FSError("Invalid file name.")


def identifier(owner, file_name):
    """File identifier in the {owner_id}_{file_name} format."""
    return f"{owner}_{file_name}"


def server_dir(server):
    return os.path.join(config.SERVERS_DIR, server)


def replica_path(server, owner, ident):
    return os.path.join(server_dir(server), owner, ident)


def is_healthy(server):
    """A storage server is healthy when its directory is accessible."""
    path = server_dir(server)
    return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)


def server_status(server):
    return ONLINE if is_healthy(server) else OFFLINE


def replica_states(owner, ident):
    states = {}
    for server in config.STORAGE_SERVERS:
        if not is_healthy(server):
            states[server] = REPLICA_UNAVAILABLE
        elif os.path.isfile(replica_path(server, owner, ident)):
            states[server] = REPLICA_OK
        else:
            states[server] = REPLICA_MISSING
    return states


def file_exists(owner, ident):
    return any(os.path.isfile(replica_path(s, owner, ident)) for s in config.STORAGE_SERVERS)


def owners():
    found = set()
    for server in config.STORAGE_SERVERS:
        directory = server_dir(server)
        if os.path.isdir(directory):
            for entry in os.listdir(directory):
                if not entry.startswith(".") and os.path.isdir(os.path.join(directory, entry)):
                    found.add(entry)
    return sorted(found)


def find_file(file_name, username):
    """Resolve a file name: the current user's file first, then any other user's file."""
    candidates = [username] + [owner for owner in owners() if owner != username]
    for owner in candidates:
        ident = identifier(owner, file_name)
        if file_exists(owner, ident):
            return owner, ident
    return None


def scan_files():
    """Return every stored file as dicts with owner, name and identifier."""
    found = {}
    for owner in owners():
        for server in config.STORAGE_SERVERS:
            directory = os.path.join(server_dir(server), owner)
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                if entry.startswith(".") or not entry.startswith(owner + "_"):
                    continue
                if not os.path.isfile(os.path.join(directory, entry)):
                    continue
                if entry not in found:
                    found[entry] = {"owner": owner, "name": entry[len(owner) + 1:], "ident": entry}
    return [found[key] for key in sorted(found)]


def read_text(owner, ident):
    for server in config.STORAGE_SERVERS:
        path = replica_path(server, owner, ident)
        if is_healthy(server) and os.path.isfile(path):
            with open(path, "rb") as handle:
                data = handle.read()
            try:
                return data.decode("utf-8")
            except UnicodeDecodeError:
                raise FSError("File is not a readable text file.")
    raise FSError("No available replica for this file.")


def _atomic_write(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = os.path.join(directory, f".{os.path.basename(path)}.{os.getpid()}.tmp")
    try:
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    except OSError:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def write_all(owner, ident, data):
    """Synchronously write the content to every healthy replica. Returns the servers written."""
    written = []
    for server in config.STORAGE_SERVERS:
        if is_healthy(server):
            _atomic_write(replica_path(server, owner, ident), data)
            written.append(server)
    return written


def delete_all(owner, ident):
    removed = 0
    for server in config.STORAGE_SERVERS:
        path = replica_path(server, owner, ident)
        if os.path.isfile(path):
            try:
                os.remove(path)
                removed += 1
            except OSError:
                pass
    return removed


def checksum(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def recover_file(owner, ident):
    """Restore missing or divergent replicas from the newest healthy copy. Returns repaired servers."""
    sources = []
    for server in config.STORAGE_SERVERS:
        path = replica_path(server, owner, ident)
        if is_healthy(server) and os.path.isfile(path):
            sources.append((os.stat(path).st_mtime_ns, path))
    if not sources:
        return []
    _, source_path = max(sources)
    with open(source_path, "rb") as handle:
        data = handle.read()
    digest = hashlib.sha256(data).hexdigest()
    repaired = []
    for server in config.STORAGE_SERVERS:
        if not is_healthy(server):
            continue
        path = replica_path(server, owner, ident)
        if os.path.isfile(path) and checksum(path) == digest:
            continue
        _atomic_write(path, data)
        repaired.append(server)
    return repaired


def recover_all():
    repairs = []
    for entry in scan_files():
        repaired = recover_file(entry["owner"], entry["ident"])
        if repaired:
            repairs.append({"ident": entry["ident"], "servers": repaired})
    return repairs


def name_version(file_name):
    """Shared per-name write counter used to invalidate client caches."""
    data = config.read_json(config.VERSIONS_FILE, {})
    if not isinstance(data, dict):
        return 0
    try:
        return int(data.get(file_name, 0))
    except (TypeError, ValueError):
        return 0


def bump_version(file_name):
    lock = ResourceLock("versions", config.DEFAULT_SYSTEM_CONFIG["operation_timeout"])
    if not lock.acquire(wait=5.0):
        raise FSError("Version store is busy, please retry later.", STATUS_BUSY)
    try:
        data = config.read_json(config.VERSIONS_FILE, {})
        if not isinstance(data, dict):
            data = {}
        data[file_name] = int(data.get(file_name, 0)) + 1
        config.write_json(config.VERSIONS_FILE, data)
    finally:
        lock.release()
