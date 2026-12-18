"""Client: session handling and a local FIFO file cache in clients/client_<PID>/cache/."""
import os
import shutil
from collections import deque

from distributed_fs import logger, settings
from distributed_fs.exceptions import AuthError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(settings.CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- helpers ----------------------------------------------------------
    def _require_login(self):
        if not self.session_id:
            raise AuthError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass

    def _evict(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    # ----- session ----------------------------------------------------------
    def login(self, username, password):
        if self.session_id is not None:
            self.logout()
        session = self.proxy.login(username, password, client_id=self.client_id)
        self.session_id = session.session_id
        self.username = session.username
        self.clear_cache()
        return session

    def logout(self):
        self._require_login()
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()

    # ----- file operations --------------------------------------------------
    def read_file(self, file_name):
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            self.cache_hits += 1
            logger.record(self.username, "CACHE_HIT", file_name, "-", "HIT")
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._evict(file_name)

    def search(self, keyword):
        self._require_login()
        cache_matches = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        storage_matches = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cache_matches, "storage": storage_matches}

    def list_files(self, username=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, username)

    def integrity_check(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)
