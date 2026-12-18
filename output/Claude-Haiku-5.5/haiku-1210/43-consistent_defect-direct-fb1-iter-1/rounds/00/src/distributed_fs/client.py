"""Client: local FIFO file cache on top of the proxy, plus session handling."""

import os
import shutil
from collections import deque

from distributed_fs.errors import NotLoggedInError
from distributed_fs.fsutils import sanitize
from distributed_fs.logger import log_event
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.client_id = os.getpid()
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client{self.client_id}", "cache")
        self.cache_queue = deque()  # cached file names, oldest first

    # ------------------------------------------------------------ session
    def _require_login(self):
        if not self.session_id:
            raise NotLoggedInError()

    def login(self, username, password):
        if self.session_id:
            return f"Already logged in as {self.username}. Please logout first."
        session_id, message = self.proxy.login(username, password, self.client_id)
        if session_id is None:
            return message
        self.session_id = session_id
        self.username = username
        return message

    def logout(self):
        if not self.session_id:
            return "Not logged in."
        self.proxy.logout(self.session_id)
        self.clear_cache()
        self.session_id = None
        self.username = None
        return "Logged out successfully."

    # -------------------------------------------------------------- cache
    def _cache_path(self, name):
        return os.path.join(self.cache_dir, sanitize(name))

    def _remove_cache_file(self, name):
        try:
            os.remove(self._cache_path(name))
        except OSError:
            pass

    def _cache_store(self, name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)
            self.cache_queue.append(name)
        with open(self._cache_path(name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)

    def _cache_load(self, name):
        if name not in self.cache_queue:
            return None
        try:
            with open(self._cache_path(name), "r", encoding="utf-8", newline="") as fh:
                return fh.read()
        except OSError:
            self._cache_drop(name)
            return None

    def _cache_drop(self, name):
        if name in self.cache_queue:
            self.cache_queue.remove(name)
        self._remove_cache_file(name)

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()
        return "Cache cleared."

    # --------------------------------------------------------- file ops
    def create_file(self, file_name, permission):
        self._require_login()
        message = self.proxy.create_file(self.session_id, file_name, permission)
        self._cache_drop(file_name)
        return message

    def read_file(self, file_name):
        self._require_login()
        cached = self._cache_load(file_name)
        if cached is not None:
            log_event(self.username, "CACHE_HIT", file_name, "HIT")
            return cached
        log_event(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)
        return message

    def delete_file(self, file_name):
        self._require_login()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._cache_drop(file_name)
        return message

    def search(self, keyword):
        self._require_login()
        results = self.proxy.search(self.session_id, keyword)
        lines = []
        seen = set()
        for r in results:
            seen.add(r["name"])
            marker = " [cached]" if r["name"] in self.cache_queue else ""
            locations = ", ".join(r["locations"]) or "none"
            lines.append(
                f"{r['identifier']}  owner={r['owner']}  permission={r['permission']}  "
                f"locations=[{locations}]{marker}"
            )
        kw = keyword.lower()
        for name in self.cache_queue:
            if kw in name.lower() and name not in seen:
                lines.append(f"{name} (local cache only)")
        return lines or ["No matching files found."]

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def integrity(self):
        self._require_login()
        return self.proxy.integrity_check(self.session_id)
