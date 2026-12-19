"""Replicated storage on storage servers plus the file metadata index."""
import os

from distributed_fs import config, logger
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock


def file_id(owner, name):
    return "{}_{}".format(owner, name)


def server_dir(server):
    return os.path.join(config.SERVERS_DIR, server)


def is_server_online(server):
    """Health check: the server directory must exist and be accessible."""
    path = server_dir(server)
    return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)


def server_status(servers):
    return {srv: ("online" if is_server_online(srv) else "offline") for srv in servers}


def replica_file(server, owner, fid):
    return os.path.join(server_dir(server), owner, fid)


def load_index():
    data = config.load_json(config.METADATA_FILE, {})
    files = data.get("files", {}) if isinstance(data, dict) else {}
    return files if isinstance(files, dict) else {}


def save_index(files):
    config.save_json(config.METADATA_FILE, {"files": files})


def update_index(mutate, owner="system"):
    """Apply mutate(files) to the metadata index under the metadata lock."""
    with FileLock("metadata", owner, wait=5,
                  busy_message="Metadata store is busy, please retry later."):
        files = load_index()
        result = mutate(files)
        save_index(files)
        return result


def _read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_text(path, content):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = "{}.{}.tmp".format(path, os.getpid())
    with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
    os.replace(tmp_path, path)


def write_replicas(owner, fid, content, servers):
    """Synchronously write the content to every online storage server."""
    written = []
    for srv in servers:
        if not is_server_online(srv):
            continue
        try:
            _write_text(replica_file(srv, owner, fid), content)
            written.append(srv)
        except OSError:
            continue
    if not written:
        raise FSError("No storage server is available.")
    return written


def integrity(owner, fid, servers, client_id, user, repair=True):
    """Check replica existence and consistency; optionally repair replicas.

    Returns a dict with keys:
      status:   CONSISTENT, REPAIRED, DEGRADED or LOST
      replicas: {server: ok|missing|corrupt|unreadable|offline|repaired}
      content:  majority content (None when LOST)
    """
    statuses = {}
    copies = {}
    for srv in servers:
        if not is_server_online(srv):
            statuses[srv] = "offline"
            continue
        path = replica_file(srv, owner, fid)
        if not os.path.isfile(path):
            statuses[srv] = "missing"
            continue
        try:
            copies[srv] = _read_text(path)
            statuses[srv] = "ok"
        except OSError:
            statuses[srv] = "unreadable"

    if not copies:
        return {"status": "LOST", "replicas": statuses, "content": None}

    ordered = [copies[srv] for srv in servers if srv in copies]
    good = max(ordered, key=ordered.count)
    repaired = False

    if repair:
        for srv in servers:
            if not is_server_online(srv):
                continue
            state = statuses[srv]
            if state == "ok" and copies[srv] == good:
                continue
            if state == "ok":
                state = "corrupt"
            try:
                _write_text(replica_file(srv, owner, fid), good)
                statuses[srv] = "repaired"
                repaired = True
                logger.log_event(client_id, user, "RECOVER_REPLICA", fid, "OK",
                                 "server={} previous={}".format(srv, state))
            except OSError:
                statuses[srv] = "{} (repair failed)".format(state)

    if any(state == "offline" for state in statuses.values()):
        status = "DEGRADED"
    elif repaired:
        status = "REPAIRED"
    elif all(state == "ok" for state in statuses.values()):
        status = "CONSISTENT"
    else:
        status = "DEGRADED"
    return {"status": status, "replicas": statuses, "content": good}


def delete_replicas(owner, fid, servers):
    for srv in servers:
        path = replica_file(srv, owner, fid)
        if is_server_online(srv) and os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass
