"""Client: session handling and a FIFO local file cache."""
import os
import shutil
from collections import deque

from distributed_fs import logger, paths
from distributed_fs.errors import FileSystemError


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.client_root = os.path.join(paths.CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_root, "cache")
        self.cache_queue = deque()  # cached file names, oldest first

    # ----- helpers -------------------------------------------------------

    def _require_login(self):
        if not self.session_id:
            raise FileSystemError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store_in_cache(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                self._remove_cache_file(self.cache_queue.popleft())

    # ----- session -------------------------------------------------------

    def login(self, username, password):
        if self.session_id:
            raise FileSystemError(f"Already logged in as {self.username}. Logout first.")
        self.session_id = self.proxy.login(username, password, self.client_id)
        self.username = username
        return "Login successful."

    def logout(self):
        self._require_login()
        message = self.proxy.logout(self.session_id)
        self.clear_cache()
        shutil.rmtree(self.client_root, ignore_errors=True)
        self.session_id = None
        self.username = None
        return message

    # ----- file operations -----------------------------------------------

    def create_file(self, file_name, permission):
        self._require_login()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_login()
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                logger.log(self.username, "CACHE_HIT", file_name, "HIT", client=self.client_id)
                return content
            self.cache_queue.remove(file_name)  # stale entry
        logger.log(self.username, "CACHE_MISS", file_name, "MISS", client=self.client_id)
        content = self.proxy.read_file(self.session_id, file_name)
        self._store_in_cache(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_login()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store_in_cache(file_name, content)
        return message

    def delete_file(self, file_name):
        self._require_login()
        message = self.proxy.delete_file(self.session_id, file_name)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)
        return message

    def search(self, keyword):
        self._require_login()
        cached = [name for name in self.cache_queue if keyword.lower() in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        cache_line = "Local cache matches: " + (", ".join(cached) if cached else "none")
        return cache_line + "\n" + remote

    def list_files(self, owner=None):
        self._require_login()
        return self.proxy.list_files(self.session_id, owner)

    def clear_cache(self):
        while self.cache_queue:
            self._remove_cache_file(self.cache_queue.popleft())
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                full_path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(full_path):
                    try:
                        os.remove(full_path)
                    except OSError:
                        pass
        return "Cache cleared."

    # ----- system management ---------------------------------------------

    def integrity(self):
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        return self.proxy.system_status(self.session_id)

    def config(self):
        return self.proxy.show_config()

    def init_system(self):
        return self.proxy.init_system()

    def cleanup(self):
        message = self.proxy.cleanup_system()
        self.cache_queue.clear()
        return message
