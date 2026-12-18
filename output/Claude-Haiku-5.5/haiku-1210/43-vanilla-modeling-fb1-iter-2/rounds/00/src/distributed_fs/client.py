"""Client process: local FIFO cache plus access to the proxy."""
import collections
import os

from distributed_fs import paths
from distributed_fs.errors import DFSError
from distributed_fs.op_log import OperationLog
from distributed_fs.storage import sha256_hex


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.pid = os.getpid()
        self.client_id = "client_{}".format(self.pid)
        self.cache_dir = os.path.join(paths.client_dir(self.client_id), "cache")
        self.cache_queue = collections.deque()
        self.session_id = None
        self.username = None
        self.log = OperationLog()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----- session -------------------------------------------------------
    def attach_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def detach_session(self):
        self.clear_cache()
        self.session_id = None
        self.username = None

    # ----- cache ---------------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _read_cache_file(self, file_name):
        try:
            with open(self._cache_path(file_name), "rb") as handle:
                return handle.read().decode("utf-8", errors="replace")
        except OSError:
            return None

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def cache_store(self, file_name, content):
        """Store or refresh a local copy; enforces FIFO capacity."""
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "wb") as handle:
            handle.write(content.encode("utf-8"))
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def search_cache(self, keyword):
        lowered = keyword.lower()
        return [name for name in self.cache_queue if lowered in name.lower()]

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        try:
            for name in os.listdir(self.cache_dir):
                target = os.path.join(self.cache_dir, name)
                if os.path.isfile(target):
                    os.remove(target)
        except OSError:
            pass

    # ----- file access ---------------------------------------------------
    def read_file(self, file_name):
        if not self.session_id:
            raise DFSError("Please login first. Usage: login <username> <password>")
        if file_name in self.cache_queue:
            cached = self._read_cache_file(file_name)
            if cached is not None:
                # Permission check and freshness validation through the proxy.
                version = self.proxy.file_version(self.session_id, file_name)
                if version == sha256_hex(cached.encode("utf-8")):
                    self.log.record(self.username, "CACHE_HIT", file_name, "SUCCESS",
                                    "client={}".format(self.client_id))
                    return cached
            self.invalidate(file_name)
        self.log.record(self.username, "CACHE_MISS", file_name, "SUCCESS",
                        "client={}".format(self.client_id))
        content = self.proxy.read_file(self.session_id, file_name)
        self.cache_store(file_name, content)
        return content

    def close(self):
        self.clear_cache()
        try:
            os.rmdir(self.cache_dir)
        except OSError:
            pass
        try:
            os.rmdir(paths.client_dir(self.client_id))
        except OSError:
            pass
