"""Client-side logic: login state, local cache and command delegation."""
import os
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.utils import (
    FileSystemError,
    complete_queue_entry,
    log_operation,
    record_queue_entry,
    write_text_atomic,
)


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_queue = deque()  # cached file names, oldest first

    # ----- session -------------------------------------------------------
    def is_logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if not self.is_logged_in():
            raise FileSystemError("Please login first.")

    def login(self, username, password):
        if self.is_logged_in():
            raise FileSystemError(f"Already logged in as {self.username}. Logout first.")
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username

    def logout(self):
        if not self.is_logged_in():
            raise FileSystemError("Not logged in.")
        self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self.clear_cache()  # the cache is session-scoped

    # ----- local cache ---------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        write_text_atomic(self._cache_path(file_name), content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_cache_file(oldest)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._forget(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass

    # ----- file operations ----------------------------------------------
    def read_file(self, file_name):
        self._require_login()
        queue_path = record_queue_entry(self.client_id, "READ_FILE", file_name)
        try:
            content = self._read_with_cache(file_name)
        except Exception:
            complete_queue_entry(queue_path, "failed")
            raise
        complete_queue_entry(queue_path, "completed")
        return content

    def _read_with_cache(self, file_name):
        if (self.cache_size > 0 and file_name in self.cache_queue
                and os.path.isfile(self._cache_path(file_name))):
            # Permission is still verified by the proxy on every access.
            self.proxy.check_read_permission(self.session_id, file_name)
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                          f"client_id={self.client_id}")
            log_operation(self.username, "READ_FILE", file_name, "SUCCESS", "source=cache")
            return content

        if file_name in self.cache_queue:
            self._forget(file_name)  # stale or missing cache entry
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                      f"client_id={self.client_id}")
        return content

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self._require_login()
        self.proxy.create_file(self.session_id, file_name, permission)
        self._forget(file_name)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)

    def search(self, keyword):
        self._require_login()
        local = [name for name in self.cache_queue
                 if keyword.lower() in name.lower()
                 and os.path.isfile(self._cache_path(name))]
        storage = self.proxy.search(self.session_id, keyword)
        return {"cache": local, "storage": storage}

    def list_files(self):
        self._require_login()
        return self.proxy.list_files(self.session_id)

    # ----- system commands ----------------------------------------------
    def integrity(self):
        return self.proxy.integrity_check()

    def status(self):
        return self.proxy.status()

    def config(self):
        return self.proxy.get_config()

    def cleanup(self):
        self.proxy.cleanup()
        self.cache_queue.clear()
