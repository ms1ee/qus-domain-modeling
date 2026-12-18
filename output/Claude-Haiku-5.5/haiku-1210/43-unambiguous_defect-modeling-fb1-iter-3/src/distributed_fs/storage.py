"""Storage server layer.

Each file is stored as two replicas, in servers/server1/<owner>/ and
servers/server2/<owner>/, named {owner_id}_{file_name}. A JSON sidecar
(<identifier>.meta.json) next to each replica records owner, size, checksum,
version and timestamps.
"""
import hashlib
import os
import time

from distributed_fs import config_store, paths

META_SUFFIX = ".meta.json"
SERVERS = paths.SERVER_NAMES


def now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def identifier(owner, name):
    return f"{owner}_{name}"


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def replica_path(server, owner, ident):
    return os.path.join(paths.user_server_dir(server, owner), ident)


def meta_path(server, owner, ident):
    return replica_path(server, owner, ident) + META_SUFFIX


def _atomic_write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


def server_status():
    """Health of each storage server based on directory accessibility."""
    status = {}
    for server in SERVERS:
        root = paths.server_root(server)
        ok = os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK | os.X_OK)
        status[server] = {"status": "healthy" if ok else "unavailable", "path": root}
    return status


def all_owners():
    owners = set()
    for server in SERVERS:
        root = paths.server_root(server)
        if os.path.isdir(root):
            for entry in os.listdir(root):
                if os.path.isdir(os.path.join(root, entry)):
                    owners.add(entry)
    return sorted(owners)


def read_meta(owner, ident):
    for server in SERVERS:
        meta = config_store.read_json(meta_path(server, owner, ident), None)
        if isinstance(meta, dict):
            return meta
    return None


def resolve(file_name, requester):
    """Find a file by name: requester's own file first, then other users' files.

    Returns (owner, identifier) or None.
    """
    if (not file_name or file_name in (".", "..")
            or "/" in file_name or "\\" in file_name):
        return None
    if requester is not None:
        own = identifier(requester, file_name)
        if read_meta(requester, own) is not None:
            return requester, own
    for owner in all_owners():
        if owner == requester:
            continue
        ident = identifier(owner, file_name)
        if read_meta(owner, ident) is not None:
            return owner, ident
    return None


def current_version(file_name, requester):
    """Version number of the file as seen by requester, or None if absent."""
    resolved = resolve(file_name, requester)
    if resolved is None:
        return None
    meta = read_meta(*resolved)
    if meta is None:
        return None
    return meta.get("version")


def distribution(owner, ident):
    return {s: os.path.isfile(replica_path(s, owner, ident)) for s in SERVERS}


def write_replicas(owner, name, data, permission, version, created_at=None):
    """Synchronously write both replicas and their metadata."""
    ident = identifier(owner, name)
    now = now_text()
    meta = {
        "identifier": ident,
        "owner": owner,
        "name": name,
        "size": len(data),
        "checksum": checksum(data),
        "version": version,
        "created_at": created_at or now,
        "modified_at": now,
        "permission": permission,
        "replicas": list(SERVERS),
    }
    for server in SERVERS:
        _atomic_write(replica_path(server, owner, ident), data)
        config_store.write_json(meta_path(server, owner, ident), meta)
    return meta


def delete_replicas(owner, ident):
    for server in SERVERS:
        for path in (replica_path(server, owner, ident), meta_path(server, owner, ident)):
            try:
                os.remove(path)
            except OSError:
                pass


def _replica_state(server, owner, ident, expected_checksum):
    """Return (state, data). state is ok, missing or corrupt."""
    path = replica_path(server, owner, ident)
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return "missing", None
    if checksum(data) != expected_checksum:
        return "corrupt", None
    return "ok", data


def replica_states(owner, ident, meta):
    expected = meta.get("checksum")
    return {s: _replica_state(s, owner, ident, expected)[0] for s in SERVERS}


def recover(owner, ident, meta):
    """Restore unavailable or corrupt replicas from a valid copy.

    Returns (good_data or None, list_of_recovered_servers).
    """
    expected = meta.get("checksum")
    good = None
    for server in SERVERS:
        state, data = _replica_state(server, owner, ident, expected)
        if state == "ok":
            good = data
            break
    if good is None:
        return None, []
    recovered = []
    for server in SERVERS:
        state, _ = _replica_state(server, owner, ident, expected)
        if state != "ok":
            _atomic_write(replica_path(server, owner, ident), good)
            config_store.write_json(meta_path(server, owner, ident), meta)
            recovered.append(server)
    return good, recovered


def all_files():
    """Return a list of (owner, identifier, meta) for every stored file."""
    seen = set()
    result = []
    for owner in all_owners():
        for server in SERVERS:
            directory = paths.user_server_dir(server, owner)
            if not os.path.isdir(directory):
                continue
            for fname in sorted(os.listdir(directory)):
                if not fname.endswith(META_SUFFIX):
                    continue
                ident = fname[:-len(META_SUFFIX)]
                if ident in seen:
                    continue
                meta = read_meta(owner, ident)
                if meta is None:
                    continue
                seen.add(ident)
                result.append((owner, ident, meta))
    return result
