"""Storage server access, replica placement, checksums and repair."""
import hashlib
import os
import uuid


class StorageServer:
    def __init__(self, server_id, directory_path):
        self.server_id = server_id
        self.directory_path = directory_path

    def is_healthy(self):
        """Health check based on directory accessibility."""
        return os.path.isdir(self.directory_path) and os.access(
            self.directory_path, os.R_OK | os.W_OK
        )

    def replica_path(self, owner, file_id):
        return os.path.join(self.directory_path, owner, file_id)

    def stored_files(self):
        """List (owner, file_id) pairs stored on this server."""
        found = []
        if not self.is_healthy():
            return found
        try:
            owners = sorted(os.listdir(self.directory_path))
        except OSError:
            return found
        for owner in owners:
            owner_dir = os.path.join(self.directory_path, owner)
            if not os.path.isdir(owner_dir):
                continue
            try:
                names = sorted(os.listdir(owner_dir))
            except OSError:
                continue
            for name in names:
                full = os.path.join(owner_dir, name)
                if os.path.isfile(full) and not name.endswith(".tmp"):
                    found.append((owner, name))
        return found


def checksum_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def atomic_write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = "%s.%s.tmp" % (path, uuid.uuid4().hex)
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


def replica_states(servers, owner, file_id, checksum):
    """Return {server_id: OK|MISSING|CORRUPT|UNAVAILABLE}."""
    states = {}
    for server in servers:
        if not server.is_healthy():
            states[server.server_id] = "UNAVAILABLE"
            continue
        path = server.replica_path(owner, file_id)
        if not os.path.isfile(path):
            states[server.server_id] = "MISSING"
            continue
        try:
            ok = checksum_bytes(_read_bytes(path)) == checksum
        except OSError:
            ok = False
        states[server.server_id] = "OK" if ok else "CORRUPT"
    return states


def write_replicas(servers, owner, file_id, data):
    """Write the file to every healthy server. Returns the written server ids."""
    written = []
    for server in servers:
        if not server.is_healthy():
            continue
        try:
            atomic_write_bytes(server.replica_path(owner, file_id), data)
            written.append(server.server_id)
        except OSError:
            continue
    return written


def remove_replicas(servers, owner, file_id):
    for server in servers:
        if not server.is_healthy():
            continue
        try:
            os.remove(server.replica_path(owner, file_id))
        except OSError:
            pass


def repair_replicas(servers, owner, file_id, checksum):
    """Detect faulty replicas and restore them from a valid copy.

    Returns (states_before, states_after, valid_data_or_None).
    """
    before = replica_states(servers, owner, file_id, checksum)
    source = None
    for server in servers:
        if before.get(server.server_id) == "OK":
            try:
                source = _read_bytes(server.replica_path(owner, file_id))
                break
            except OSError:
                continue
    if source is None:
        return before, before, None
    for server in servers:
        if before.get(server.server_id) in ("MISSING", "CORRUPT"):
            try:
                atomic_write_bytes(server.replica_path(owner, file_id), source)
            except OSError:
                pass
    after = replica_states(servers, owner, file_id, checksum)
    return before, after, source
