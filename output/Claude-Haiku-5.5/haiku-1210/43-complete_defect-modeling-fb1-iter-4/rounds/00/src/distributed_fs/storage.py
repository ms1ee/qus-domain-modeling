"""Storage server access: replicas live in servers/<server>/<owner>/<owner>_<name>."""
import os

from distributed_fs import paths

STORAGE_SERVERS = paths.STORAGE_SERVERS


def server_dir(server):
    return os.path.join(paths.SERVERS_DIR, server)


def owner_dir(server, owner):
    return os.path.join(server_dir(server), owner)


def replica_path(server, owner, file_id):
    return os.path.join(owner_dir(server, owner), file_id)


def server_online(server):
    """Health check: the server directory exists and is accessible."""
    directory = server_dir(server)
    return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK | os.X_OK)


def ensure_server_dirs():
    for server in STORAGE_SERVERS:
        os.makedirs(server_dir(server), exist_ok=True)


def read_replica(server, owner, file_id):
    if not server_online(server):
        return None
    try:
        with open(replica_path(server, owner, file_id), "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except OSError:
        return None


def replica_exists(server, owner, file_id):
    return server_online(server) and os.path.isfile(replica_path(server, owner, file_id))


def write_replica(server, owner, file_id, content):
    """Write a full replica. Returns False if the server is unavailable."""
    if not server_online(server):
        return False
    os.makedirs(owner_dir(server, owner), exist_ok=True)
    target = replica_path(server, owner, file_id)
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
    os.replace(tmp, target)
    return True


def delete_replica(server, owner, file_id):
    if not server_online(server):
        return False
    try:
        os.remove(replica_path(server, owner, file_id))
    except FileNotFoundError:
        pass
    return True


def file_exists(owner, file_id):
    return any(replica_exists(server, owner, file_id) for server in STORAGE_SERVERS)


def file_name_of(file_id, owner):
    return file_id[len(owner) + 1:]


def all_files():
    """Return {file_id: owner} for every file found on online storage servers."""
    result = {}
    for server in STORAGE_SERVERS:
        if not server_online(server):
            continue
        for owner in sorted(os.listdir(server_dir(server))):
            directory = owner_dir(server, owner)
            if not os.path.isdir(directory):
                continue
            for fname in os.listdir(directory):
                if fname.endswith(".tmp") or not fname.startswith(owner + "_"):
                    continue
                if os.path.isfile(os.path.join(directory, fname)):
                    result.setdefault(fname, owner)
    return result


def find_file(name, username):
    """Resolve a file name: the user's own file first, then another user's file.

    Returns (owner, file_id) or None.
    """
    own_id = f"{username}_{name}"
    if file_exists(username, own_id):
        return username, own_id
    for file_id, owner in sorted(all_files().items()):
        if owner != username and file_name_of(file_id, owner) == name:
            return owner, file_id
    return None


def describe(file_id, owner):
    """Inspect every replica of a file.

    Returns dict with 'replicas' ({server: ok|missing|unavailable}),
    'contents' ({server: content} for readable replicas) and 'state'
    (consistent | degraded | inconsistent | lost).
    """
    replicas = {}
    contents = {}
    for server in STORAGE_SERVERS:
        if not server_online(server):
            replicas[server] = "unavailable"
            continue
        content = read_replica(server, owner, file_id)
        if content is None:
            replicas[server] = "missing"
        else:
            replicas[server] = "ok"
            contents[server] = content
    if not contents:
        state = "lost"
    elif len(contents) < len(STORAGE_SERVERS):
        state = "degraded"
    elif len(set(contents.values())) > 1:
        state = "inconsistent"
    else:
        state = "consistent"
    return {"replicas": replicas, "contents": contents, "state": state}


def files_on_server(server):
    """Sorted list of file ids stored on one storage server."""
    names = []
    if not server_online(server):
        return names
    for owner in sorted(os.listdir(server_dir(server))):
        directory = owner_dir(server, owner)
        if not os.path.isdir(directory):
            continue
        for fname in os.listdir(directory):
            if not fname.endswith(".tmp") and os.path.isfile(os.path.join(directory, fname)):
                names.append(fname)
    return sorted(names)
