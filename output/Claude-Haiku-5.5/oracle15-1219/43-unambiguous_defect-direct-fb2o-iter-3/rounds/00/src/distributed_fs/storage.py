"""Replica storage helpers for the storage servers.

Each file is stored as `servers/<server>/<owner>/<owner>_<name>` on every
healthy storage server, providing two replicas per file.
"""

import hashlib
import os
import re
import tempfile

from distributed_fs.errors import ValidationError
from distributed_fs.settings import SERVER_NAMES, SERVERS_DIR

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]*$")


def validate_name(name):
    """Validate a file name; raise ValidationError when invalid."""
    if (
        not isinstance(name, str)
        or not name
        or len(name) > 128
        or not _NAME_RE.match(name)
        or ".." in name
    ):
        raise ValidationError(
            "Invalid file name. Use letters, digits, '.', '_' or '-', starting with a letter or digit."
        )
    return name


def file_id(owner, name):
    """Unique file identifier in the form {owner_id}_{file_name}."""
    return f"{owner}_{name}"


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def server_available(server):
    """Health check: the storage server directory exists and is accessible."""
    root = os.path.join(SERVERS_DIR, server)
    return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)


def server_owner_dir(server, owner):
    return os.path.join(SERVERS_DIR, server, owner)


def replica_path(server, owner, fid):
    return os.path.join(server_owner_dir(server, owner), fid)


def replica_exists(server, owner, fid):
    return server_available(server) and os.path.isfile(replica_path(server, owner, fid))


def write_replica(server, owner, fid, data):
    """Atomically write one replica."""
    directory = server_owner_dir(server, owner)
    os.makedirs(directory, exist_ok=True)
    final_path = os.path.join(directory, fid)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", dir=directory)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, final_path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def delete_replica(server, owner, fid):
    if not server_available(server):
        return
    try:
        os.remove(replica_path(server, owner, fid))
    except OSError:
        pass


def inspect_replica(server, owner, fid, expected_checksum):
    """Return (state, data). State is one of ok, missing, corrupt, unavailable."""
    if not server_available(server):
        return "unavailable", None
    try:
        with open(replica_path(server, owner, fid), "rb") as fh:
            data = fh.read()
    except OSError:
        return "missing", None
    if checksum(data) != expected_checksum:
        return "corrupt", data
    return "ok", data
