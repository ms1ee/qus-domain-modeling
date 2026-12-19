"""Replica storage on the storage server directories.

Layout: servers/<server>/<owner>/<owner>_<name>
"""

import hashlib
import os

from distributed_fs.config import SERVERS_DIR


def server_available(server):
    """Health check: the server directory exists and is readable and writable."""
    directory = os.path.join(SERVERS_DIR, server)
    return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)


def replica_path(server, owner, file_id):
    return os.path.join(SERVERS_DIR, server, owner, file_id)


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def write_replica(server, owner, file_id, data):
    """Atomically write one replica. Returns True on success."""
    if not server_available(server):
        return False
    path = replica_path(server, owner, file_id)
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        return True
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


def read_replica(server, owner, file_id):
    """Return the replica bytes, or None if unavailable or missing."""
    if not server_available(server):
        return None
    try:
        with open(replica_path(server, owner, file_id), "rb") as f:
            return f.read()
    except OSError:
        return None


def remove_replica(server, owner, file_id):
    try:
        os.remove(replica_path(server, owner, file_id))
    except OSError:
        pass


def replica_state(server, owner, file_id, expected_checksum):
    """Return OK, MISSING, CORRUPT or DOWN for one replica."""
    if not server_available(server):
        return "DOWN"
    path = replica_path(server, owner, file_id)
    if not os.path.isfile(path):
        return "MISSING"
    data = read_replica(server, owner, file_id)
    if data is None:
        return "DOWN"
    return "OK" if checksum(data) == expected_checksum else "CORRUPT"
