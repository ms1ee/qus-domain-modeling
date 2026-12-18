"""Simulated storage servers. Every file is kept as two replicas."""
import hashlib
import os
import uuid
from dataclasses import dataclass

from distributed_fs import logger, settings
from distributed_fs.exceptions import FileMissingError, FSError, StorageUnavailableError


@dataclass
class StorageServer:
    server_id: str
    directory_path: str

    def is_available(self):
        return os.path.isdir(self.directory_path) and os.access(
            self.directory_path, os.R_OK | os.W_OK
        )

    @property
    def status(self):
        return "online" if self.is_available() else "offline"


def _read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_text_atomic(path, text):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = os.path.join(
        directory, f".{os.path.basename(path)}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    )
    with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    os.replace(tmp_path, path)


def _checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StorageCluster:
    def __init__(self, base_dir=None, server_ids=None):
        base = base_dir or settings.SERVERS_DIR
        ids = server_ids or settings.STORAGE_SERVER_IDS
        self.servers = [StorageServer(sid, os.path.join(base, sid)) for sid in ids]

    def available_servers(self):
        return [server for server in self.servers if server.is_available()]

    def replica_path(self, server, owner, file_name):
        return os.path.join(server.directory_path, owner, f"{owner}_{file_name}")

    def _holders(self, owner, file_name):
        return [
            server
            for server in self.available_servers()
            if os.path.isfile(self.replica_path(server, owner, file_name))
        ]

    def has_replica(self, owner, file_name):
        return bool(self._holders(owner, file_name))

    def find_owners(self, file_name):
        return sorted({owner for (owner, name) in self.list_files() if name == file_name})

    def write_replicas(self, owner, file_name, content):
        """Synchronously write the content to every available replica."""
        targets = self.available_servers()
        if not targets:
            raise StorageUnavailableError()
        for server in targets:
            _write_text_atomic(self.replica_path(server, owner, file_name), content)
        return [server.server_id for server in targets]

    def read_content(self, owner, file_name):
        holders = self._holders(owner, file_name)
        if not holders:
            raise FileMissingError("File not found.")
        try:
            content = _read_text(self.replica_path(holders[0], owner, file_name))
        except OSError as exc:
            raise FSError(f"Failed to read file: {exc}") from exc
        self.recover(owner, file_name)
        return content

    def recover(self, owner, file_name):
        """Copy the file from an available replica to missing replicas."""
        holders = self._holders(owner, file_name)
        if not holders:
            return []
        holder_ids = {server.server_id for server in holders}
        try:
            source = _read_text(self.replica_path(holders[0], owner, file_name))
        except OSError:
            return []
        recovered = []
        for server in self.available_servers():
            if server.server_id in holder_ids:
                continue
            _write_text_atomic(self.replica_path(server, owner, file_name), source)
            recovered.append(server.server_id)
        if recovered:
            logger.record(
                owner,
                "RECOVER_REPLICA",
                f"{owner}_{file_name}",
                "-",
                f"SUCCESS:{','.join(recovered)}",
            )
        return recovered

    def delete_replicas(self, owner, file_name):
        for server in self.servers:
            path = self.replica_path(server, owner, file_name)
            if server.is_available() and os.path.isfile(path):
                os.remove(path)

    def list_files(self):
        """Return {(owner, file_name): {server_id: path}} for all stored files."""
        result = {}
        for server in self.available_servers():
            try:
                owners = sorted(os.listdir(server.directory_path))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(server.directory_path, owner)
                if not os.path.isdir(owner_dir):
                    continue
                prefix = f"{owner}_"
                try:
                    entries = sorted(os.listdir(owner_dir))
                except OSError:
                    continue
                for entry in entries:
                    if entry.startswith(".") or not entry.startswith(prefix):
                        continue
                    path = os.path.join(owner_dir, entry)
                    name = entry[len(prefix):]
                    if not name or not os.path.isfile(path):
                        continue
                    result.setdefault((owner, name), {})[server.server_id] = path
        return result

    def check_integrity(self):
        """Verify existence and content of every replica; repair missing copies."""
        report = []
        for (owner, name), _placements in sorted(self.list_files().items()):
            replicas = {}
            checksums = {}
            for server in self.servers:
                if not server.is_available():
                    replicas[server.server_id] = "offline"
                    continue
                path = self.replica_path(server, owner, name)
                if not os.path.isfile(path):
                    replicas[server.server_id] = "missing"
                    continue
                try:
                    checksums[server.server_id] = _checksum(_read_text(path))
                    replicas[server.server_id] = "present"
                except OSError:
                    replicas[server.server_id] = "unreadable"

            if len(set(checksums.values())) > 1:
                status = "inconsistent"
            elif all(value == "present" for value in replicas.values()):
                status = "consistent"
            else:
                status = "degraded"

            if status == "degraded" and checksums:
                recovered = self.recover(owner, name)
                for server_id in recovered:
                    replicas[server_id] = "recovered"
                if recovered and all(
                    value in ("present", "recovered") for value in replicas.values()
                ):
                    status = "recovered"

            report.append(
                {
                    "owner": owner,
                    "file_name": name,
                    "identifier": f"{owner}_{name}",
                    "replicas": dict(sorted(replicas.items())),
                    "status": status,
                }
            )
        return report
