"""Client: wraps the proxy with a per-client local cache."""
import os
import shutil
from collections import deque

from distributed_fs.oplog import log_operation
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.settings import validate_file_name


class Client:
    """A client process. Its cache lives in clients/client_<PID>/cache/."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = None
        self.pid = os.getpid()
        self.cache_dir = os.path.join(CLIENTS_DIR, f"client_{self.pid}", "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()

    # ------------------------------------------------------------------ #
    # Session
    # ------------------------------------------------------------------ #
    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        record = self.proxy.get_session(session_id)
        self.clear_cache()
        self.session_id = session_id
        self.username = record["username"]
        self.client_id = record["client_id"]
        return session_id

    def logout(self):
        message = self.proxy.logout(self.session_id)
        self.clear_cache()
        self.session_id = None
        self.username = None
        self.client_id = None
        return message

    def close(self):
        """Log out if needed and remove this process's cache directory."""
        if self.session_id is not None:
            try:
                self.logout()
            except Exception:
                self.session_id = None
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)

    # ------------------------------------------------------------------ #
    # File operations
    # ------------------------------------------------------------------ #
    def read_file(self, file_name):
        validate_file_name(file_name)
        if file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name)):
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as fh:
                    content = fh.read()
            except OSError:
                content = None
            if content is not None:
                log_operation("CACHE_HIT", user=self.username, client=self.client_id,
                              target=file_name, result="HIT")
                return content
            self.cache_queue.remove(file_name)

        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        validate_file_name(file_name)
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)
        return message

    def create_file(self, file_name, permission):
        validate_file_name(file_name)
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        validate_file_name(file_name)
        message = self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)
        return message

    def search(self, keyword):
        storage_results = self.proxy.search_files(self.session_id, keyword)
        key = str(keyword).lower()
        cached = [n for n in self.cache_queue if key in n.lower()]
        return {"storage": storage_results, "cache": cached}

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    # ------------------------------------------------------------------ #
    # Cache management
    # ------------------------------------------------------------------ #
    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        return "Cache cleared."

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.popleft()
            self._remove_file(oldest)

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_file(file_name)

    def _remove_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass
