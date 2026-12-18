"""Storage servers: replicated file storage, health checks and recovery.

Layout:
  servers/<server>/<owner>/<owner>_<file_name>
  servers/metadata.json   (owner, name, size, checksum, timestamps)

The two configured storage servers each hold one replica of every file,
so every file has two copies. Writes go to every online server synchronously.
A replica that is missing, corrupted or on an unavailable server is rebuilt
from a healthy copy.
"""

import hashlib
import os

from distributed_fs import config, logger
from distributed_fs.errors import FSError


class StorageCluster:
    def __init__(self, server_names):
        self.servers = [str(name) for name in server_names]

    @staticmethod
    def sha256(data):
        return hashlib.sha256(data).hexdigest()

    def server_dir(self, server):
        return os.path.join(config.SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(config.SERVERS_DIR, server, owner, file_id)

    def is_online(self, server):
        path = self.server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health(self):
        return {server: ("ONLINE" if self.is_online(server) else "OFFLINE")
                for server in self.servers}

    def locations(self, file_id, owner):
        if not owner:
            return []
        return [server for server in self.servers
                if os.path.isfile(self.replica_path(server, owner, file_id))]

    # ----- metadata -----

    def load_metadata(self):
        data = config.read_json(config.METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def save_metadata(self, metadata):
        config.write_json(config.METADATA_FILE, metadata)

    # ----- replica operations -----

    def write_content(self, owner, file_id, data):
        """Synchronously write data to every online server. Returns written servers."""
        written = []
        for server in self.servers:
            if not self.is_online(server):
                continue
            config.write_bytes(self.replica_path(server, owner, file_id), data)
            written.append(server)
        if not written:
            raise FSError("No storage server is available.")
        return written

    def _inspect(self, server, owner, file_id, checksum):
        if not self.is_online(server):
            return "UNAVAILABLE", None
        path = self.replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return "MISSING", None
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            return "MISSING", None
        if checksum is not None and self.sha256(data) != checksum:
            return "CORRUPTED", None
        return "OK", data

    def scan(self, file_id, meta):
        """Return (good_bytes_or_None, {server: status})."""
        owner = meta["owner"]
        checksum = meta.get("checksum")
        statuses = {}
        good = None
        for server in self.servers:
            status, data = self._inspect(server, owner, file_id, checksum)
            statuses[server] = status
            if status == "OK" and good is None:
                good = data
        return good, statuses

    def repair(self, file_id, meta, data, statuses):
        """Rebuild every non-OK replica from good data. Returns repaired servers."""
        repaired = []
        for server, status in statuses.items():
            if status == "OK":
                continue
            config.write_bytes(self.replica_path(server, meta["owner"], file_id), data)
            repaired.append(server)
            logger.log("system", "RECOVER_REPLICA", file_id, "SUCCESS",
                       f"server={server} previous_status={status}")
        return repaired

    def read_content(self, file_id, meta):
        good, statuses = self.scan(file_id, meta)
        if good is None:
            raise FSError("No healthy replica is available for this file.")
        if any(status != "OK" for status in statuses.values()):
            self.repair(file_id, meta, good, statuses)
        return good

    def check_file(self, file_id, meta):
        """Integrity check with automatic recovery. Returns consistency report."""
        good, statuses = self.scan(file_id, meta)
        if good is None:
            return {"consistent": False, "replicas": statuses}
        repaired = []
        if any(status != "OK" for status in statuses.values()):
            repaired = self.repair(file_id, meta, good, statuses)
        final = {}
        for server, status in statuses.items():
            final[server] = "RECOVERED" if server in repaired else status
        consistent = all(value in ("OK", "RECOVERED") for value in final.values())
        return {"consistent": consistent, "replicas": final}

    def remove_replicas(self, owner, file_id):
        for server in self.servers:
            path = self.replica_path(server, owner, file_id)
            try:
                os.remove(path)
            except OSError:
                pass
