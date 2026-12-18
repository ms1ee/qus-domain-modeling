"""Replicated storage on the storage servers (servers/server1, servers/server2).

Every file is stored on both servers as servers/<server>/<owner>/<owner>_<name>.
Writes are synchronous to all available servers. Reads fall back to any healthy
copy, and missing or corrupted copies are recovered from a good copy.
"""

import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import write_text_atomic
from distributed_fs.paths import SERVER_NAMES, SERVERS_DIR, server_root

STATE_OK = "OK"
STATE_MISSING = "MISSING"
STATE_CORRUPT = "CORRUPT"
STATE_UNAVAILABLE = "UNAVAILABLE"
STATE_UNREADABLE = "UNREADABLE"
STATE_RECOVERED = "RECOVERED"

STATUS_CONSISTENT = "CONSISTENT"
STATUS_RECOVERED = "RECOVERED"
STATUS_DEGRADED = "DEGRADED"
STATUS_UNRECOVERABLE = "UNRECOVERABLE"


def checksum_of(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read()


class StorageCluster:
    def __init__(self, servers=SERVER_NAMES):
        self.servers = tuple(servers)

    def is_available(self, server):
        """Health check: the server directory must exist and be accessible."""
        root = server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health(self):
        return {
            server: {"available": self.is_available(server), "path": server_root(server)}
            for server in self.servers
        }

    @staticmethod
    def replica_path(server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def locations(self, owner, file_id):
        return [
            server for server in self.servers
            if self.is_available(server) and os.path.isfile(self.replica_path(server, owner, file_id))
        ]

    def write_replicas(self, owner, file_id, content):
        """Synchronously write the content to every available server."""
        written = []
        for server in self.servers:
            if not self.is_available(server):
                continue
            try:
                write_text_atomic(self.replica_path(server, owner, file_id), content)
            except OSError:
                continue
            written.append(server)
        if not written:
            raise FSError("No storage server is available for this operation.")
        return written

    def _read_replica(self, server, owner, file_id):
        if not self.is_available(server):
            return None
        path = self.replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return None
        try:
            return _read_text(path)
        except OSError:
            return None

    def read_replicas(self, owner, file_id, expected=None):
        """Return (content, missing_servers).

        The content is taken from a replica matching the expected checksum when
        possible. missing_servers lists available servers lacking the file.
        """
        contents = {server: self._read_replica(server, owner, file_id) for server in self.servers}
        chosen = None
        for server in self.servers:
            candidate = contents[server]
            if candidate is not None and (expected is None or checksum_of(candidate) == expected):
                chosen = candidate
                break
        if chosen is None:
            for server in self.servers:
                if contents[server] is not None:
                    chosen = contents[server]
                    break
        if chosen is None:
            raise FSError("File data is unavailable on all storage servers.")
        missing = [s for s in self.servers if contents[s] is None and self.is_available(s)]
        return chosen, missing

    def repair_replicas(self, owner, file_id, content, servers):
        """Copy good content onto the given servers. Returns the repaired servers."""
        repaired = []
        for server in servers:
            if not self.is_available(server):
                continue
            try:
                write_text_atomic(self.replica_path(server, owner, file_id), content)
            except OSError:
                continue
            repaired.append(server)
        return repaired

    def delete_replicas(self, owner, file_id):
        for server in self.servers:
            if not self.is_available(server):
                continue
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass

    def check_integrity(self, owner, file_id, expected=None):
        """Verify replicas, recover bad copies from a good one, and report the result."""
        states = {}
        good = None
        for server in self.servers:
            if not self.is_available(server):
                states[server] = STATE_UNAVAILABLE
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                states[server] = STATE_MISSING
                continue
            try:
                content = _read_text(path)
            except OSError:
                states[server] = STATE_UNREADABLE
                continue
            if expected is not None and checksum_of(content) != expected:
                states[server] = STATE_CORRUPT
                continue
            states[server] = STATE_OK
            if good is None:
                good = content

        if all(state == STATE_OK for state in states.values()):
            return {
                "status": STATUS_CONSISTENT,
                "replicas": states,
                "locations": [s for s in self.servers if states[s] == STATE_OK],
            }
        if good is None:
            return {"status": STATUS_UNRECOVERABLE, "replicas": states, "locations": []}

        for server, state in list(states.items()):
            if state in (STATE_MISSING, STATE_CORRUPT, STATE_UNREADABLE):
                try:
                    write_text_atomic(self.replica_path(server, owner, file_id), good)
                except OSError:
                    continue
                states[server] = STATE_RECOVERED

        healthy = all(state in (STATE_OK, STATE_RECOVERED) for state in states.values())
        return {
            "status": STATUS_RECOVERED if healthy else STATUS_DEGRADED,
            "replicas": states,
            "locations": [s for s in self.servers if states[s] in (STATE_OK, STATE_RECOVERED)],
        }
