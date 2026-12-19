"""Storage servers: replica placement, health checks, recovery and metadata.

Every file is stored on both storage servers at
servers/<server>/<owner>/<owner>_<file_name>. File metadata is kept in
servers/metadata.json.
"""

import hashlib
import os

from distributed_fs.common import (
    METADATA_FILE, SERVERS_DIR, STORAGE_SERVERS, FSError,
    make_file_id, now_iso, read_json, write_json,
)
from distributed_fs.locking import ResourceLock

METADATA_LOCK_TIMEOUT = 30


def content_checksum(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def server_dir(server):
    return os.path.join(SERVERS_DIR, server)


def replica_path(server, owner, file_name):
    return os.path.join(SERVERS_DIR, server, owner, make_file_id(owner, file_name))


def server_online(server):
    """Health check: the storage node directory must exist and be accessible."""
    path = server_dir(server)
    return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)


def server_status():
    return {server: ("online" if server_online(server) else "offline")
            for server in STORAGE_SERVERS}


def read_replica(path):
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError):
        return None


def write_replica(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)


def new_metadata(owner, file_name, content):
    return {
        "file_id": make_file_id(owner, file_name),
        "owner": owner,
        "name": file_name,
        "created": now_iso(),
        "size": len(content.encode("utf-8")),
        "checksum": content_checksum(content),
        "replicas": list(STORAGE_SERVERS),
    }


def write_replicas(meta, content):
    """Synchronously write content to every replica of the file."""
    for server in meta["replicas"]:
        write_replica(replica_path(server, meta["owner"], meta["name"]), content)


def remove_replicas(meta):
    for server in meta["replicas"]:
        try:
            os.remove(replica_path(server, meta["owner"], meta["name"]))
        except OSError:
            pass


def replica_states(meta):
    """Return {server: consistent | missing | corrupt | server_down}."""
    states = {}
    for server in meta["replicas"]:
        if not server_online(server):
            states[server] = "server_down"
            continue
        content = read_replica(replica_path(server, meta["owner"], meta["name"]))
        if content is None:
            states[server] = "missing"
        elif content_checksum(content) != meta["checksum"]:
            states[server] = "corrupt"
        else:
            states[server] = "consistent"
    return states


def recover_replicas(meta):
    """Rebuild missing or corrupt replicas from a healthy copy.

    Returns the list of repaired servers. Raises FSError when no healthy copy exists.
    """
    states = replica_states(meta)
    if all(state == "consistent" for state in states.values()):
        return []
    good = None
    for server, state in states.items():
        if state == "consistent":
            good = read_replica(replica_path(server, meta["owner"], meta["name"]))
            break
    if good is None:
        raise FSError("No healthy replica available for recovery.")
    repaired = []
    for server, state in states.items():
        if state != "consistent":
            write_replica(replica_path(server, meta["owner"], meta["name"]), good)
            repaired.append(server)
    return repaired


def read_content(meta):
    """Read file content from the first healthy replica and repair others."""
    content = None
    for server in meta["replicas"]:
        candidate = read_replica(replica_path(server, meta["owner"], meta["name"]))
        if candidate is not None and content_checksum(candidate) == meta["checksum"]:
            content = candidate
            break
    if content is None:
        raise FSError("No healthy replica is available for this file.")
    if any(state != "consistent" for state in replica_states(meta).values()):
        try:
            recover_replicas(meta)
        except FSError:
            pass
    return content


def load_metadata():
    data = read_json(METADATA_FILE, {"files": {}})
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        return {"files": {}}
    return data


def update_metadata(mutator, timeout=METADATA_LOCK_TIMEOUT):
    """Apply mutator(files_dict) under the metadata lock and persist the result."""
    lock = ResourceLock("metadata", owner="proxy", timeout=timeout)
    if not lock.acquire(wait=10):
        raise FSError("System busy, please retry later.")
    try:
        data = load_metadata()
        result = mutator(data["files"])
        write_json(METADATA_FILE, data)
        return result
    finally:
        lock.release()


def integrity_report(repair=True):
    """Check existence and content of every replica of every file."""
    report = []
    for file_id, meta in sorted(load_metadata()["files"].items()):
        states = replica_states(meta)
        repaired = []
        if repair and any(state != "consistent" for state in states.values()):
            try:
                repaired = recover_replicas(meta)
            except FSError:
                repaired = []
            states = replica_states(meta)
        if all(state == "consistent" for state in states.values()):
            status = "repaired" if repaired else "consistent"
        else:
            status = "unrecoverable"
        report.append({
            "file_id": file_id,
            "owner": meta["owner"],
            "name": meta["name"],
            "replicas": states,
            "repaired": repaired,
            "status": status,
        })
    return report
