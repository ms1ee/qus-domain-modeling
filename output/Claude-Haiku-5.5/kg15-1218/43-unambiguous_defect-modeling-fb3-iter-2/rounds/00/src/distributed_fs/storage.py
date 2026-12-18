"""Storage server replicas: layout, health checks, checksums and recovery.

Every file is stored as servers/<server>/<owner>/<owner>_<name> on both
storage servers. Writes are synchronous to every healthy server.
"""
import hashlib
import os
import tempfile

from distributed_fs.errors import FSError
from distributed_fs.paths import server_root

STATE_OK = "OK"
STATE_MISSING = "MISSING"
STATE_CORRUPTED = "CORRUPTED"
STATE_DOWN = "SERVER DOWN"
STATE_RECOVERED = "RECOVERED"


def checksum(data):
    """SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def is_healthy(server):
    """Health check: the server directory must exist and be accessible."""
    root = server_root(server)
    return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)


def replica_dir(server, owner):
    return os.path.join(server_root(server), owner)


def replica_path(server, owner, key):
    return os.path.join(replica_dir(server, owner), key)


def write_replica(server, owner, key, data):
    """Atomically write one replica. Returns False if the server is unavailable."""
    if not is_healthy(server):
        return False
    directory = replica_dir(server, owner)
    try:
        os.makedirs(directory, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp_")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, replica_path(server, owner, key))
        except BaseException:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise
    except OSError:
        return False
    return True


def remove_replica(server, owner, key):
    """Remove one replica. Returns False if the server is unavailable."""
    if not is_healthy(server):
        return False
    try:
        os.remove(replica_path(server, owner, key))
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True


def inspect_replica(server, owner, key, expected_sum):
    """Return (state, data) for one replica."""
    if not is_healthy(server):
        return STATE_DOWN, None
    try:
        with open(replica_path(server, owner, key), "rb") as f:
            data = f.read()
    except OSError:
        return STATE_MISSING, None
    if checksum(data) != expected_sum:
        return STATE_CORRUPTED, None
    return STATE_OK, data


def inspect(owner, key, expected_sum, servers):
    """Return {server: (state, data)} for every server."""
    return {s: inspect_replica(s, owner, key, expected_sum) for s in servers}


def fetch(owner, key, expected_sum, servers):
    """Read a valid copy and repair any unavailable replicas from it.

    Returns (data, repaired_servers).
    """
    states = inspect(owner, key, expected_sum, servers)
    good = None
    for s in servers:
        state, data = states[s]
        if state == STATE_OK:
            good = data
            break
    if good is None:
        raise FSError("Data unavailable: no valid replica found.")
    repaired = []
    for s in servers:
        if states[s][0] != STATE_OK and write_replica(s, owner, key, good):
            repaired.append(s)
    return good, repaired


def count_files(server):
    """Count stored replica files on a server (ignores temporary files)."""
    total = 0
    for _, _, filenames in os.walk(server_root(server)):
        total += sum(1 for n in filenames if not n.startswith(".tmp_"))
    return total
