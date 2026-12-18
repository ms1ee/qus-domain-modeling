"""Client side: session handling, FIFO local cache and file operations."""
import os
import shutil
from collections import deque

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.protocol import STATUS_ERROR, STATUS_UNAUTHORIZED, Response

LOGIN_REQUIRED = "Please login first."


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_id = f"client{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()
        self.hit_count = 0
        self.miss_count = 0

    # ------------------------------------------------------------ session

    def login(self, username, password):
        if self.session_id:
            return Response(STATUS_ERROR, f"Already logged in as {self.username}.")
        response = self.proxy.login(username, password)
        if response.ok:
            self.session_id = response.data
            self.username = username
        return response

    def logout(self):
        if not self.session_id:
            return Response(STATUS_UNAUTHORIZED, "Not logged in.")
        response = self.proxy.logout(self.session_id)
        self.session_id = None
        self.username = None
        self._purge_cache()
        return response

    def disconnect(self):
        """Release session, cache and per-client temporary resources."""
        if self.session_id:
            self.logout()
        self._purge_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # -------------------------------------------------------------- cache

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            if oldest != file_name:
                self._remove_cache_file(oldest)
            else:
                self.cache_queue.append(oldest)
                break

    def _invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _purge_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def clear_cache(self):
        self._purge_cache()
        return Response(0, "Cache cleared.")

    # ---------------------------------------------------------- file ops

    def read_file(self, file_name):
        """Return file content, served from the local cache when possible."""
        if not self.session_id:
            raise FSError(LOGIN_REQUIRED, STATUS_UNAUTHORIZED)
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            self.hit_count += 1
            log_operation(self.username, "CACHE_HIT", file_name, "HIT")
            with open(path, "r", encoding="utf-8", errors="replace", newline="") as handle:
                return handle.read()
        self.miss_count += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def check_access(self, file_name, operation):
        return self.proxy.check_access(self.session_id, file_name, operation)

    def create_file(self, file_name, permission="writable"):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def write_file(self, file_name, content):
        response = self.proxy.write_file(self.session_id, file_name, content)
        if response.ok and self.cache_size > 0:
            self._store(file_name, content)
        return response

    def delete_file(self, file_name):
        response = self.proxy.delete_file(self.session_id, file_name)
        if response.ok:
            self._invalidate(file_name)
        return response

    def search(self, keyword):
        response = self.proxy.search_files(self.session_id, keyword)
        needle = (keyword or "").lower()
        local = [name for name in self.cache_queue if needle in name.lower()]
        local_text = "Local cache: " + (", ".join(local) if local else "no matches")
        return Response(response.status_code, local_text + "\n" + response.message)

    def list_files(self, target_user=None):
        return self.proxy.list_files(self.session_id, target_user)
