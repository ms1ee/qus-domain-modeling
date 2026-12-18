"""Replicated file storage on the storage server directories.

Every file is stored on server1 and server2 under
servers/server{id}/{owner}/{owner}_{file_name}. File metadata (owner,
size, checksum, version, replicas) is kept in servers/file_index.json.
"""
import hashlib
import os
from datetime import datetime

from distributed_fs import config, paths
from distributed_fs.errors import (
    FileBusy,
    FileExists,
    FileNotFound,
    InvalidArgument,
    StorageUnavailable,
)
from distributed_fs.lock import acquire_lock

INDEX_FILE = os.path.join(paths.SERVERS_DIR, "file_index.json")
INDEX_LOCK = "file_index"
MAX_FILE_BYTES = 500 * 1024
MAX_NAME_LENGTH = 128
ILLEGAL_NAME_CHARS = set('/\\:*?"<>|\0')
BUSY_MESSAGE = "File is being written by another process, please retry later."


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def checksum(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def identifier_for(owner, file_name):
    return f"{owner}_{file_name}"


def validate_name(file_name):
    if (
        not file_name
        or file_name in (".", "..")
        or file_name.startswith(".")
        or len(file_name) > MAX_NAME_LENGTH
        or any(ch in ILLEGAL_NAME_CHARS for ch in file_name)
    ):
        raise InvalidArgument("Invalid file name.")


def server_name(server_id):
    return f"server{server_id}"


def server_healthy(server_id):
    """Health check: the storage server directory must exist and be accessible."""
    path = paths.server_dir(server_id)
    return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)


def _read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_text(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
    os.replace(tmp_path, path)


class Storage:
    def __init__(self, operation_timeout=30):
        self.operation_timeout = int(operation_timeout)

    # ----- index handling -------------------------------------------------
    @staticmethod
    def load_index():
        data = config.read_json(INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    def _update_index(self, mutate):
        with acquire_lock(
            INDEX_LOCK,
            self.operation_timeout,
            wait_seconds=self.operation_timeout,
            busy_message="Storage index is busy, please retry later.",
        ):
            index = self.load_index()
            result = mutate(index)
            config.write_json_atomic(INDEX_FILE, index)
            return result

    def _file_lock(self, identifier):
        return acquire_lock(
            f"file_{identifier}",
            self.operation_timeout,
            wait_seconds=0,
            busy_message=BUSY_MESSAGE,
        )

    # ----- replica helpers ------------------------------------------------
    @staticmethod
    def replica_path(server_id, owner, identifier):
        return os.path.join(paths.user_server_dir(server_id, owner), identifier)

    def _replica_states(self, identifier, entry):
        """Return ({server_name: state}, good_content_or_None).

        State is one of: ok, missing, corrupted, unavailable.
        """
        states = {}
        good = None
        for server_id in paths.SERVER_IDS:
            key = server_name(server_id)
            if not server_healthy(server_id):
                states[key] = "unavailable"
                continue
            path = self.replica_path(server_id, entry["owner"], identifier)
            if not os.path.isfile(path):
                states[key] = "missing"
                continue
            try:
                content = _read_text(path)
            except (OSError, UnicodeDecodeError):
                states[key] = "corrupted"
                continue
            if checksum(content) != entry.get("checksum"):
                states[key] = "corrupted"
                continue
            states[key] = "ok"
            if good is None:
                good = content
        return states, good

    def _write_all(self, identifier, owner, content):
        """Synchronously write content to every healthy storage server."""
        written = []
        for server_id in paths.SERVER_IDS:
            if not server_healthy(server_id):
                continue
            try:
                _write_text(self.replica_path(server_id, owner, identifier), content)
                written.append(server_name(server_id))
            except OSError:
                continue
        if not written:
            raise StorageUnavailable()
        return written

    # ----- public operations ----------------------------------------------
    def resolve(self, username, file_name):
        """Resolve a file name to an identifier.

        The user's own file is preferred; otherwise another user's file of
        that name is used. Returns None when nothing matches.
        """
        if not username:
            return None
        index = self.load_index()
        identifier = identifier_for(username, file_name)
        if identifier in index:
            return identifier
        for key in sorted(index):
            entry = index[key]
            if isinstance(entry, dict) and entry.get("name") == file_name:
                return key
        return None

    def get_entry(self, identifier):
        entry = self.load_index().get(identifier)
        return dict(entry) if isinstance(entry, dict) else None

    def create(self, owner, file_name):
        validate_name(file_name)
        identifier = identifier_for(owner, file_name)

        def mutate(index):
            if identifier in index:
                raise FileExists()
            written = self._write_all(identifier, owner, "")
            stamp = now_iso()
            index[identifier] = {
                "owner": owner,
                "name": file_name,
                "size": 0,
                "checksum": checksum(""),
                "version": 1,
                "created": stamp,
                "modified": stamp,
                "replicas": written,
            }
            return identifier

        return self._update_index(mutate)

    def write(self, identifier, content):
        size = len(content.encode("utf-8"))
        if size > MAX_FILE_BYTES:
            raise InvalidArgument("File exceeds the 500KB size limit.")
        with self._file_lock(identifier):
            def mutate(index):
                entry = index.get(identifier)
                if not isinstance(entry, dict):
                    raise FileNotFound()
                written = self._write_all(identifier, entry["owner"], content)
                entry.update(
                    size=size,
                    checksum=checksum(content),
                    version=int(entry.get("version", 0)) + 1,
                    modified=now_iso(),
                    replicas=written,
                )
                return dict(entry)

            return self._update_index(mutate)

    def read(self, identifier):
        entry = self.get_entry(identifier)
        if entry is None:
            raise FileNotFound()
        states, good = self._replica_states(identifier, entry)
        if good is None:
            raise StorageUnavailable("No intact replica of this file is available.")
        if any(state != "ok" for state in states.values()):
            self.recover(identifier)
        return good

    def recover(self, identifier):
        """Restore missing or corrupted replicas from an intact copy.

        Returns the list of server names that were repaired.
        """
        entry = self.get_entry(identifier)
        if entry is None:
            return []
        states, good = self._replica_states(identifier, entry)
        if good is None:
            return []
        targets = [
            sid for sid in paths.SERVER_IDS
            if states[server_name(sid)] in ("missing", "corrupted") and server_healthy(sid)
        ]
        if not targets:
            return []
        repaired = []
        try:
            with self._file_lock(identifier):
                for server_id in targets:
                    try:
                        _write_text(self.replica_path(server_id, entry["owner"], identifier), good)
                        repaired.append(server_name(server_id))
                    except OSError:
                        continue

                if repaired:
                    healthy_now = [
                        server_name(sid) for sid in paths.SERVER_IDS
                        if states[server_name(sid)] == "ok" or server_name(sid) in repaired
                    ]

                    def mutate(index):
                        current = index.get(identifier)
                        if isinstance(current, dict):
                            current["replicas"] = healthy_now

                    self._update_index(mutate)
        except FileBusy:
            return []
        return repaired

    def delete(self, identifier):
        with self._file_lock(identifier):
            def mutate(index):
                entry = index.get(identifier)
                if not isinstance(entry, dict):
                    raise FileNotFound()
                for server_id in paths.SERVER_IDS:
                    path = self.replica_path(server_id, entry["owner"], identifier)
                    try:
                        if os.path.isfile(path):
                            os.remove(path)
                    except OSError:
                        pass
                del index[identifier]
                return entry

            return self._update_index(mutate)

    def describe(self, identifier, entry):
        states, _ = self._replica_states(identifier, entry)
        return {
            "identifier": identifier,
            "name": entry.get("name"),
            "owner": entry.get("owner"),
            "size": entry.get("size", 0),
            "version": entry.get("version", 1),
            "replicas": [key for key, state in states.items() if state == "ok"],
            "states": states,
        }

    def search(self, keyword):
        needle = keyword.lower()
        index = self.load_index()
        results = []
        for identifier in sorted(index):
            entry = index[identifier]
            if isinstance(entry, dict) and needle in str(entry.get("name", "")).lower():
                results.append(self.describe(identifier, entry))
        return results

    def list_owner(self, owner):
        index = self.load_index()
        results = []
        for identifier in sorted(index):
            entry = index[identifier]
            if isinstance(entry, dict) and entry.get("owner") == owner:
                results.append(self.describe(identifier, entry))
        return results

    def distribution(self):
        index = self.load_index()
        result = {}
        for identifier in sorted(index):
            entry = index[identifier]
            if isinstance(entry, dict):
                result[identifier] = self.describe(identifier, entry)["replicas"]
        return result

    def integrity(self):
        """Check every file's replicas, repairing them when possible."""
        results = []
        index = self.load_index()
        for identifier in sorted(index):
            entry = index[identifier]
            if not isinstance(entry, dict):
                continue
            states, good = self._replica_states(identifier, entry)
            repaired = []
            if any(state != "ok" for state in states.values()):
                repaired = self.recover(identifier)
                states, good = self._replica_states(identifier, entry)
            if good is None:
                status = "lost"
            elif all(state == "ok" for state in states.values()):
                status = "consistent"
            else:
                status = "degraded"
            results.append({
                "identifier": identifier,
                "name": entry.get("name"),
                "owner": entry.get("owner"),
                "status": status,
                "replicas": states,
                "repaired": repaired,
            })
        return results

    def server_status(self):
        status = {}
        for server_id in paths.SERVER_IDS:
            status[server_name(server_id)] = {
                "status": "online" if server_healthy(server_id) else "offline",
                "path": paths.server_dir(server_id),
            }
        return status
