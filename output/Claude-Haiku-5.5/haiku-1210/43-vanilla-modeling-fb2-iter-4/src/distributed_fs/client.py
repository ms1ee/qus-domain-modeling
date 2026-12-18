"""Client: local FIFO file cache and convenience wrappers around the proxy."""
import os
import shutil
from collections import deque

from distributed_fs.logger import log_event
from distributed_fs.paths import CLIENTS_DIR, current_client_id


class Client:
    """A client process with its own cache directory clients/client_<PID>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = current_client_id()
        self.client_root = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_root, "cache")
        os.makedirs(self.cache_dir, exist_ok=True)
        self.session_id = None
        self.username = None
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0

    # ----- cache helpers -------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop_cache_entry(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _store_in_cache(self, file_name, content):
        """Store content in the cache; FIFO eviction keeps at most cache_size files."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                full = os.path.join(self.cache_dir, entry)
                if os.path.isfile(full):
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        return "Cache cleared."

    # ----- session -------------------------------------------------------
    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id is None:
            raise PermissionError("Not logged in.")
        message = self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()
        return message

    def cleanup(self):
        """Release cache and temporary resources of this client."""
        self.clear_cache()
        shutil.rmtree(self.client_root, ignore_errors=True)

    # ----- file operations -----------------------------------------------
    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        if file_name in self.cache_queue:
            content = None
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8") as handle:
                    content = handle.read()
            except OSError:
                self._drop_cache_entry(file_name)
            if content is not None:
                self.cache_hits += 1
                log_event(self.username or "-", "CACHE_HIT", file_name, "HIT",
                          details=f"client={self.client_id}")
                return content
        self.cache_misses += 1
        log_event(self.username or "-", "CACHE_MISS", file_name, "MISS",
                  details=f"client={self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store_in_cache(file_name, content)
        return content

    def create_file(self, file_name, permission="private"):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)
        if file_name in self.cache_queue:
            self._store_in_cache(file_name, content)
        return message

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self._drop_cache_entry(file_name)
        return message

    def search(self, keyword):
        needle = str(keyword).lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        storage = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "storage": storage}

    def list_files(self):
        rows = self.proxy.list_files(self.session_id)
        for row in rows:
            row["cached"] = row["file_name"] in self.cache_queue
        return rows

    def clear_cache_command(self):
        return self.clear_cache()
