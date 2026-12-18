"""Client: session handling and a local FIFO file cache (clients/client_<PID>/cache/)."""
import os
import shutil
from collections import deque

from distributed_fs.logger import log_event
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.utils import FSError, read_bytes, validate_name, write_bytes_atomic


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = "client_%d" % os.getpid()
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()

    # ----------------------------------------------------------- internals

    def _require_session(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cached(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store_cache(self, file_name, content):
        """Store content in the cache; a new entry evicts the oldest one (FIFO)."""
        if self.cache_size <= 0:
            return
        write_bytes_atomic(self._cache_path(file_name), content.encode("utf-8"))
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                self._remove_cached(self.cache_queue.popleft())

    # ------------------------------------------------------------- session

    def login(self, username, password):
        if self.session_id:
            raise FSError("Already logged in as %s. Please logout first." % self.username)
        session_id = self.proxy.login(username, password, self.client_id)
        self.session_id = session_id
        self.username = username
        self.cache_queue.clear()
        os.makedirs(self.cache_dir, exist_ok=True)
        return "Login successful."

    def logout(self):
        self._require_session()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)
        return "Logged out."

    # --------------------------------------------------------------- cache

    def clear_cache(self):
        while self.cache_queue:
            self._remove_cached(self.cache_queue.popleft())
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        return "Cache cleared."

    # ---------------------------------------------------------- file access

    def read_file(self, file_name):
        self._require_session()
        validate_name(file_name)
        if file_name in self.cache_queue:
            try:
                content = read_bytes(self._cache_path(file_name)).decode("utf-8", errors="replace")
            except OSError:
                self.cache_queue.remove(file_name)
            else:
                log_event(self.username, "CACHE_HIT", file_name, "HIT", "client=%s" % self.client_id)
                return content
        log_event(self.username, "CACHE_MISS", file_name, "MISS", "client=%s" % self.client_id)
        content = self.proxy.read_file(self.session_id, file_name)
        self._store_cache(file_name, content)
        return content

    def create_file(self, file_name, permission="private"):
        self._require_session()
        validate_name(file_name)
        return self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        self._require_session()
        validate_name(file_name)
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store_cache(file_name, content)
        return message

    def delete_file(self, file_name):
        self._require_session()
        validate_name(file_name)
        message = self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self._remove_cached(file_name)
        return message

    def search(self, keyword):
        self._require_session()
        cache_matches = [n for n in self.cache_queue if str(keyword).lower() in n.lower()]
        server_matches = self.proxy.search(self.session_id, keyword)
        return {"cache": cache_matches, "servers": server_matches}

    def list_files(self):
        self._require_session()
        return self.proxy.list_files(self.session_id)
