"""Storage server replica management (two replicas per file)."""
import collections
import os
import uuid

from .paths import SERVER_NAMES, SERVERS_DIR, server_root


def replica_path(server, owner, file_id):
    """Path of a replica: servers/<server>/<owner>/<file_id>."""
    return os.path.join(SERVERS_DIR, server, owner, file_id)


def is_server_healthy(server):
    """Health check: the storage directory exists and is accessible."""
    root = server_root(server)
    return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)


def _atomic_write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
    os.replace(tmp_path, path)


def _read(path):
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except OSError:
        return None


def write_replicas(owner, file_id, content):
    """Synchronously write the content to every storage server.

    Returns the list of servers that were written successfully.
    """
    written = []
    for server in SERVER_NAMES:
        try:
            _atomic_write(replica_path(server, owner, file_id), content)
            written.append(server)
        except OSError:
            continue
    return written


def delete_replicas(owner, file_id):
    """Remove all replicas of a file."""
    for server in SERVER_NAMES:
        try:
            os.remove(replica_path(server, owner, file_id))
        except OSError:
            pass


def replica_contents(owner, file_id):
    """Return {server: content or None} for every storage server."""
    return {server: _read(replica_path(server, owner, file_id)) for server in SERVER_NAMES}


def majority_content(contents):
    """Pick the most common available content (ties resolved by server order)."""
    values = [contents[s] for s in SERVER_NAMES if contents.get(s) is not None]
    if not values:
        return None
    counts = collections.Counter(values)
    best = max(counts.values())
    for server in SERVER_NAMES:
        value = contents.get(server)
        if value is not None and counts[value] == best:
            return value
    return None


def sync_replicas(owner, file_id):
    """Repair missing or divergent replicas from the available copies.

    Returns (content, recovered_servers). content is None if no copy exists.
    """
    contents = replica_contents(owner, file_id)
    good = majority_content(contents)
    if good is None:
        return None, []
    recovered = []
    for server in SERVER_NAMES:
        if contents[server] != good:
            try:
                _atomic_write(replica_path(server, owner, file_id), good)
                recovered.append(server)
            except OSError:
                pass
    return good, recovered
