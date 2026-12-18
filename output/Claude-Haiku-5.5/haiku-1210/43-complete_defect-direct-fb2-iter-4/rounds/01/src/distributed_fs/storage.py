"""Storage server access: replica I/O, health checks and replica reconciliation.

Layout: servers/<server>/<owner>/<owner>_<file_name>
"""

import os
import time

from distributed_fs.config import OFFLINE_MARKER, SERVERS_DIR, STORAGE_SERVERS


def server_dir(server):
    return os.path.join(SERVERS_DIR, server)


def owner_dir(server, owner):
    return os.path.join(SERVERS_DIR, server, owner)


def replica_path(server, owner, file_id):
    return os.path.join(SERVERS_DIR, server, owner, file_id)


def is_healthy(server):
    """A storage server is healthy when its directory exists, is accessible and not marked offline."""
    base = server_dir(server)
    if not os.path.isdir(base):
        return False
    if os.path.exists(os.path.join(base, OFFLINE_MARKER)):
        return False
    return os.access(base, os.R_OK | os.W_OK | os.X_OK)


def server_status(server):
    return "ONLINE" if is_healthy(server) else "OFFLINE"


def write_replica(server, owner, file_id, content):
    if not is_healthy(server):
        return False
    path = replica_path(server, owner, file_id)
    try:
        os.makedirs(owner_dir(server, owner), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.{time.time_ns()}.tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)
    except OSError:
        return False
    return True


def read_replica(server, owner, file_id):
    if not is_healthy(server):
        return None
    path = replica_path(server, owner, file_id)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError):
        return None


def remove_replica(server, owner, file_id):
    if not is_healthy(server):
        return False
    try:
        os.remove(replica_path(server, owner, file_id))
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True


def replica_state(server, owner, file_id):
    if not is_healthy(server):
        return "UNAVAILABLE"
    return "OK" if os.path.isfile(replica_path(server, owner, file_id)) else "MISSING"


def _choose_content(contents, fresh_servers, expected_size):
    """Pick the most trustworthy copy: fresh replicas first, then majority, then expected size."""
    if not contents:
        return None
    fresh = set(fresh_servers or [])
    pool = {s: c for s, c in contents.items() if s in fresh} or contents
    best, best_key = None, None
    for server, content in pool.items():
        key = (
            sum(1 for value in contents.values() if value == content),
            server in fresh,
            len(content.encode("utf-8")) == expected_size,
        )
        if best_key is None or key > best_key:
            best, best_key = content, key
    return best


def reconcile(owner, file_id, fresh_servers, expected_size, repair=True):
    """Check all replicas of a file, and (optionally) recover missing or corrupted copies."""
    states, contents = {}, {}
    for server in STORAGE_SERVERS:
        if not is_healthy(server):
            states[server] = "UNAVAILABLE"
            continue
        content = read_replica(server, owner, file_id)
        if content is None:
            states[server] = "MISSING"
        else:
            contents[server] = content
            states[server] = "OK"

    degraded = any(state == "UNAVAILABLE" for state in states.values())
    good = _choose_content(contents, fresh_servers, expected_size)
    if good is None:
        return {"states": states, "content": None, "consistent": False,
                "repaired": [], "holders": [], "degraded": degraded}

    bad = []
    for server in STORAGE_SERVERS:
        if states[server] == "UNAVAILABLE":
            continue
        if contents.get(server) == good:
            continue
        bad.append(server)
        if states[server] == "OK":
            states[server] = "CORRUPTED"

    repaired = []
    if repair:
        for server in bad:
            if write_replica(server, owner, file_id, good):
                repaired.append(server)

    holders = [s for s in STORAGE_SERVERS if contents.get(s) == good or s in repaired]
    return {"states": states, "content": good, "consistent": not bad,
            "repaired": repaired, "holders": holders, "degraded": degraded}
