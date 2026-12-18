"""Client access layer with a local FIFO file cache.

Cache copies are stored as cache_dir/<file_name>. A cache hit is served
locally after verifying the copy still matches the shared metadata, so
updates made by other processes are never masked by stale data.
"""
import collections
import os
import shutil

from distributed_fs.common import sha256_bytes
from distributed_fs.errors import DFSError
from distributed_fs.logger import OperationLogger
from distributed_fs.paths import CLIENTS_DIR, client_root
from distributed_fs.permissions import check
from distributed_fs.storage import StorageManager


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.pid = os.getpid()
        self.client_id = f"client_{self.pid}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_queue = collections.deque()
        self._cache_sha = {}
        self._storage = StorageManager(proxy.system_config)
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_source = None

    # ----- helpers ----------------------------------------------------------
    def _user(self):
        return self.username or "-"

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _evict(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._cache_sha.pop(file_name, None)
        self._remove_cache_file(file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        data = content.encode("utf-8")
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as handle:
            handle.write(data)
        self._cache_sha[file_name] = sha256_bytes(data)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            self._evict(self.cache_queue[0])

    def _read_from_cache(self, file_name):
        """Return cached content on a valid hit, otherwise None."""
        if file_name not in self.cache_queue:
            return None
        path = self._cache_path(file_name)
        if not os.path.isfile(path):
            self._evict(file_name)
            return None
        expected = self._cache_sha.get(file_name)
        if expected is not None:
            record = self._storage.lookup(self.username or "", file_name)
            if record is None or record.get("sha256") != expected:
                self._evict(file_name)
                return None
            if not check(self._user(), record["owner"], record["file_id"], "read"):
                raise DFSError("Permission denied.")
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            self._evict(file_name)
            return None
        OperationLogger.log(self._user(), "CACHE_HIT", file_name, "HIT")
        return data.decode("utf-8", errors="replace")

    def _drop_all_cache(self):
        count = len(self.cache_queue)
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        self._cache_sha.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        return count

    # ----- session ----------------------------------------------------------
    def login(self, username, password):
        if self.session_id:
            raise DFSError(f"Already logged in as {self.username}.")
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id:
            self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self._drop_all_cache()
        shutil.rmtree(client_root(self.client_id), ignore_errors=True)

    def disconnect(self):
        if self.session_id:
            self.logout()
        else:
            self._drop_all_cache()
            shutil.rmtree(client_root(self.client_id), ignore_errors=True)

    # ----- file operations --------------------------------------------------
    def read_file(self, file_name):
        content = self._read_from_cache(file_name)
        if content is not None:
            self.cache_hits += 1
            self.last_source = "local cache"
            return content
        self.cache_misses += 1
        OperationLogger.log(self._user(), "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self.last_source = "storage server"
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        file_id = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return file_id

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        file_id = self.proxy.delete_file(self.session_id, file_name)
        self._evict(file_name)
        return file_id

    def search(self, keyword):
        needle = keyword.lower()
        local = [name for name in self.cache_queue if needle in name.lower()]
        remote = self.proxy.search(self.session_id, keyword)
        return local, remote

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def integrity(self):
        return self.proxy.integrity(self.session_id)

    def system_status(self):
        return self.proxy.system_status()

    def get_config(self):
        return self.proxy.get_config()

    def cleanup(self):
        self.proxy.cleanup()
        self.cache_queue.clear()
        self._cache_sha.clear()

    # ----- cache management -------------------------------------------------
    def clear_cache(self):
        count = self._drop_all_cache()
        OperationLogger.log(self._user(), "CLEAR_CACHE", result=f"SUCCESS: {count} entries")
        return count

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0
