"""Client: keeps a local LRU cache of recently accessed files and talks to the proxy."""
import os
import shutil
from collections import deque

from distributed_fs import operation_log as oplog
from distributed_fs import paths
from distributed_fs.errors import ProxyError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = f"client_{os.getpid()}"
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, self.client_id, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = deque()

    # ------------------------------------------------------------ session
    def is_logged_in(self):
        return self.session_id is not None

    def _require_login(self):
        if not self.session_id:
            raise ProxyError("Please login first.", 401)

    def login(self, username, password):
        if self.session_id:
            raise ProxyError(f"Already logged in as {self.username}. Please logout first.", 409)
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return self.session_id

    def logout(self):
        if not self.session_id:
            return
        try:
            self.proxy.logout(self.session_id)
        except ProxyError:
            pass
        self.drop_cache()
        shutil.rmtree(os.path.join(paths.CLIENTS_DIR, self.client_id), ignore_errors=True)
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------ cache
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_store(self, file_name, content):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            victim = self.cache_queue.popleft()
            try:
                os.remove(self._cache_path(victim))
            except OSError:
                pass

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def drop_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        self.cache_queue.clear()

    def clear_cache(self):
        self.drop_cache()
        oplog.log_operation(self.username or "-", "CACHE_CLEARED", None, "SUCCESS")

    # ------------------------------------------------------------ file operations
    def read_file(self, file_name):
        self._require_login()
        path = self._cache_path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            oplog.log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS")
            return content
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        oplog.log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def create_file(self, file_name, permission):
        self._require_login()
        self.proxy.create_file(self.session_id, file_name, permission)
        self._cache_store(file_name, "")

    def write_file(self, file_name, content):
        self._require_login()
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)

    def delete_file(self, file_name):
        self._require_login()
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)

    def file_info(self, file_name):
        self._require_login()
        return self.proxy.file_info(self.session_id, file_name)

    def search_files(self, keyword):
        self._require_login()
        needle = keyword.lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        storage = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "storage": storage}

    def list_files(self, target_user=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, target_user)

    # ------------------------------------------------------------ system operations
    def integrity_check(self):
        return self.proxy.integrity_check()

    def status(self):
        return self.proxy.status()

    def config_info(self):
        return self.proxy.config_info()

    def init_system(self):
        self.proxy.init_system()

    def cleanup_system(self):
        self.proxy.cleanup_system()
        self.drop_cache()
