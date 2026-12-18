"""Storage servers (servers/server1, servers/server2) with two replicas per file.

Layout: servers/<server>/<owner>/<owner>_<name>      (content)
        servers/<server>/<owner>/<owner>_<name>.meta (metadata JSON)
"""
import hashlib
import os
import time

from distributed_fs import paths
from distributed_fs.config_manager import read_json, write_json
from distributed_fs.errors import DFSError

META_SUFFIX = ".meta"
TEMP_SUFFIX = ".tmp"
MAX_NAME_LENGTH = 128
_INVALID_CHARS = set('/\\:*?"<>|')

OK = "OK"
MISSING = "MISSING"
CORRUPTED = "CORRUPTED"
UNAVAILABLE = "UNAVAILABLE"


def validate_file_name(name):
    if not isinstance(name, str) or not name.strip():
        raise DFSError("Invalid file name.")
    if (any(ch in _INVALID_CHARS or ord(ch) < 32 for ch in name)
            or name in (".", "..") or name.startswith(".")
            or name.endswith((META_SUFFIX, TEMP_SUFFIX))
            or len(name) > MAX_NAME_LENGTH):
        raise DFSError("Invalid file name.")
    return name


def make_fid(owner, name):
    return f"{owner}_{name}"


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def _read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def _atomic_write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}{TEMP_SUFFIX}"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


class StorageCluster:
    def __init__(self):
        self.server_names = list(paths.SERVER_NAMES)

    # ----- paths and health -----
    def _owner_dir(self, server, owner):
        return os.path.join(paths.server_dir(server), owner)

    def _data_path(self, server, owner, name):
        return os.path.join(self._owner_dir(server, owner), make_fid(owner, name))

    def _meta_path(self, server, owner, name):
        return self._data_path(server, owner, name) + META_SUFFIX

    def is_healthy(self, server):
        directory = paths.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def _healthy_servers(self):
        return [s for s in self.server_names if self.is_healthy(s)]

    def health_status(self):
        return {s: ("online" if self.is_healthy(s) else "offline") for s in self.server_names}

    # ----- queries -----
    def exists(self, owner, name):
        for s in self._healthy_servers():
            if os.path.isfile(self._data_path(s, owner, name)) or \
                    os.path.isfile(self._meta_path(s, owner, name)):
                return True
        return False

    def owner_names(self):
        owners = set()
        for s in self._healthy_servers():
            base = paths.server_dir(s)
            try:
                entries = os.listdir(base)
            except OSError:
                continue
            for entry in entries:
                if os.path.isdir(os.path.join(base, entry)):
                    owners.add(entry)
        return sorted(owners)

    def find_owner(self, user, name):
        """Prefer the current user's file; otherwise search other users' files."""
        if self.exists(user, name):
            return user
        for owner in self.owner_names():
            if owner != user and self.exists(owner, name):
                return owner
        return None

    def _server_files(self, server):
        found = []
        base = paths.server_dir(server)
        try:
            owners = sorted(os.listdir(base))
        except OSError:
            return found
        for owner in owners:
            odir = os.path.join(base, owner)
            if not os.path.isdir(odir):
                continue
            prefix = owner + "_"
            try:
                fnames = sorted(os.listdir(odir))
            except OSError:
                continue
            for fname in fnames:
                if fname.endswith(META_SUFFIX) or fname.endswith(TEMP_SUFFIX):
                    continue
                if fname.startswith(prefix) and len(fname) > len(prefix):
                    found.append((owner, fname[len(prefix):]))
        return found

    def list_files(self):
        """Sorted unique (owner, name) pairs across healthy servers."""
        result = set()
        for s in self._healthy_servers():
            result.update(self._server_files(s))
        return sorted(result)

    def distribution(self):
        result = {}
        for s in self.server_names:
            if self.is_healthy(s):
                result[s] = [make_fid(o, n) for o, n in self._server_files(s)]
            else:
                result[s] = None
        return result

    def _read_meta_any(self, owner, name):
        for s in self._healthy_servers():
            p = self._meta_path(s, owner, name)
            if os.path.isfile(p):
                meta = read_json(p, None)
                if isinstance(meta, dict):
                    return meta
        return None

    # ----- mutations -----
    def write_replicas(self, owner, name, data):
        """Synchronously write content and metadata to every healthy server."""
        healthy = self._healthy_servers()
        if not healthy:
            raise DFSError("No storage server is available.")
        existing = self._read_meta_any(owner, name) or {}
        now = time.time()
        meta = {
            "owner": owner,
            "name": name,
            "size": len(data),
            "checksum": checksum(data),
            "created": existing.get("created", now),
            "modified": now,
        }
        written = []
        for s in healthy:
            os.makedirs(self._owner_dir(s, owner), exist_ok=True)
            _atomic_write_bytes(self._data_path(s, owner, name), data)
            write_json(self._meta_path(s, owner, name), meta)
            written.append(s)
        return written

    def delete_replicas(self, owner, name):
        for s in self._healthy_servers():
            for p in (self._data_path(s, owner, name), self._meta_path(s, owner, name)):
                if os.path.isfile(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

    def read_verified(self, owner, name):
        """Return content from the first replica whose checksum matches its metadata."""
        meta = self._read_meta_any(owner, name)
        expected = meta.get("checksum") if meta else None
        for s in self._healthy_servers():
            p = self._data_path(s, owner, name)
            if not os.path.isfile(p):
                continue
            data = _read_bytes(p)
            if expected is None or checksum(data) == expected:
                return data
        raise DFSError("File content is unavailable: no intact replica found.")

    def check_file(self, owner, name):
        """Per-server replica state: OK, MISSING, CORRUPTED or UNAVAILABLE."""
        meta = self._read_meta_any(owner, name)
        expected = meta.get("checksum") if meta else None
        states = {}
        for s in self.server_names:
            if not self.is_healthy(s):
                states[s] = UNAVAILABLE
                continue
            p = self._data_path(s, owner, name)
            if not os.path.isfile(p):
                states[s] = MISSING
            elif expected is None or checksum(_read_bytes(p)) == expected:
                states[s] = OK
            else:
                states[s] = CORRUPTED
        return states

    def recover(self, owner, name):
        """Restore missing or corrupted replicas from an intact copy. Returns restored servers."""
        meta = self._read_meta_any(owner, name)
        if not meta or "checksum" not in meta:
            return []
        expected = meta["checksum"]
        good = None
        for s in self._healthy_servers():
            p = self._data_path(s, owner, name)
            if os.path.isfile(p):
                data = _read_bytes(p)
                if checksum(data) == expected:
                    good = data
                    break
        if good is None:
            return []
        recovered = []
        for s in self._healthy_servers():
            p = self._data_path(s, owner, name)
            if os.path.isfile(p) and checksum(_read_bytes(p)) == expected:
                continue
            _atomic_write_bytes(p, good)
            write_json(self._meta_path(s, owner, name), meta)
            recovered.append(s)
        return recovered
