"""Storage server access: replicas, health checks, consistency checks and recovery."""

import hashlib
import os
import tempfile
import time

from distributed_fs import settings
from distributed_fs.errors import FSError


def checksum(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def server_path(server):
    return os.path.join(settings.SERVERS_DIR, server)


def replica_path(server, owner, identifier):
    return os.path.join(settings.SERVERS_DIR, server, owner, identifier)


def is_healthy(server):
    """A storage node is available when its directory exists and is accessible."""
    path = server_path(server)
    return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)


def server_health(servers):
    return {server: is_healthy(server) for server in servers}


def read_text(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_file(path, content):
    """Atomically write a replica using a unique temporary file, safe under concurrent writers."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        for attempt in range(20):
            try:
                os.replace(tmp_path, path)
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def write_replicas(servers, owner, identifier, content):
    """Synchronously write content to every available storage server."""
    written = []
    for server in servers:
        if not is_healthy(server):
            continue
        try:
            _write_file(replica_path(server, owner, identifier), content)
            written.append(server)
        except OSError:
            continue
    if not written:
        raise FSError("No storage server is available.")
    return written


def replica_state(server, owner, identifier, expected):
    """Return OK, MISSING, CORRUPT or UNAVAILABLE for one replica."""
    if not is_healthy(server):
        return "UNAVAILABLE"
    path = replica_path(server, owner, identifier)
    if not os.path.isfile(path):
        return "MISSING"
    try:
        content = read_text(path)
    except (OSError, ValueError):
        return "CORRUPT"
    return "OK" if checksum(content) == expected else "CORRUPT"


def replica_status(servers, owner, identifier, expected):
    return {server: replica_state(server, owner, identifier, expected) for server in servers}


def read_valid(servers, owner, identifier, expected):
    """Return the content of the first replica that passes the integrity check, or None."""
    for server in servers:
        if replica_state(server, owner, identifier, expected) == "OK":
            try:
                return read_text(replica_path(server, owner, identifier))
            except (OSError, ValueError):
                continue
    return None


def recover(servers, owner, identifier, expected):
    """Rebuild every damaged or unavailable replica from a valid copy."""
    good = read_valid(servers, owner, identifier, expected)
    if good is None:
        raise FSError("Data loss: no valid replica is available.")
    recovered = []
    for server in servers:
        if replica_state(server, owner, identifier, expected) == "OK":
            continue
        try:
            _write_file(replica_path(server, owner, identifier), good)
            recovered.append(server)
        except OSError:
            continue
    return recovered


def ensure_consistent(servers, owner, identifier, expected):
    """Check replicas, recover if needed. Returns (content, statuses_before, recovered).

    If another process repaired the replicas concurrently, a failed recovery attempt
    is tolerated as long as a valid copy can still be read.
    """
    statuses = replica_status(servers, owner, identifier, expected)
    recovered = []
    if any(state != "OK" for state in statuses.values()):
        try:
            recovered = recover(servers, owner, identifier, expected)
        except FSError:
            recovered = []
    content = read_valid(servers, owner, identifier, expected)
    if content is None:
        raise FSError("Data loss: no valid replica is available.")
    return content, statuses, recovered


def delete_replicas(servers, owner, identifier):
    for server in servers:
        try:
            os.remove(replica_path(server, owner, identifier))
        except OSError:
            pass


def iter_replicas(servers):
    """Yield (server, owner, filename) for every stored replica file."""
    for server in servers:
        base = server_path(server)
        if not os.path.isdir(base):
            continue
        for owner in sorted(os.listdir(base)):
            owner_dir = os.path.join(base, owner)
            if not os.path.isdir(owner_dir):
                continue
            for fname in sorted(os.listdir(owner_dir)):
                if fname.endswith(".tmp"):
                    continue
                if os.path.isfile(os.path.join(owner_dir, fname)):
                    yield server, owner, fname
