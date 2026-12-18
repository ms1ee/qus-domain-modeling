"""Client: local cache management in front of the proxy."""
import collections
import os
import shutil

from distributed_fs.logger import log_operation
from distributed_fs.settings import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.session_id = None
        self.username = None
        self.client_dir = os.path.join(CLIENTS_DIR, "client_{}".format(os.getpid()))
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_queue = collections.deque()
        self.last_read_hit = False

    # ------------------------------------------------------------ cache helpers
    def _cache_path(self, file_name):
        if (not file_name or file_name in (".", "..") or "/" in file_name
                or "\\" in file_name or os.sep in file_name):
            return None
        return os.path.join(self.cache_dir, file_name)

    def _touch(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)

    def _store(self, file_name, content):
        path = self._cache_path(file_name)
        if path is None or self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self._touch(file_name)
        while len(self.cache_queue) > self.cache_size:
            old_name = self.cache_queue.popleft()
            old_path = self._cache_path(old_name)
            if old_path and os.path.isfile(old_path):
                try:
                    os.remove(old_path)
                except OSError:
                    pass

    # ------------------------------------------------------------- session ops
    def login(self, username, password):
        session_id, message = self.proxy.login(username, password, cache_dir=self.cache_dir)
        if session_id is None:
            return message
        self.session_id = session_id
        self.username = username
        return message

    def logout(self):
        if self.session_id is None:
            return "Not logged in."
        self.proxy.logout(self.session_id)
        shutil.rmtree(self.client_dir, ignore_errors=True)
        self.cache_queue.clear()
        self.session_id = None
        self.username = None
        return "Logged out."

    # --------------------------------------------------------------- file ops
    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        path = self._cache_path(file_name)
        if path is not None and os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except OSError:
                content = None
            if content is not None:
                self._touch(file_name)
                self.last_read_hit = True
                log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                              "cache_dir={}".format(self.cache_dir))
                return content

        self.last_read_hit = False
        log_operation(self.username, "CACHE_MISS", file_name, "MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)
        return message

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        path = self._cache_path(file_name)
        if path and os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        return message

    def search(self, keyword):
        results = []
        if os.path.isdir(self.cache_dir):
            for name in sorted(os.listdir(self.cache_dir)):
                if keyword.lower() in name.lower():
                    results.append({"file": name, "owner": self.username or "-", "location": "local cache"})
        for item in self.proxy.search(self.session_id, keyword):
            results.append({
                "file": item["file"],
                "owner": item["owner"],
                "location": "storage: " + (", ".join(item["servers"]) or "none"),
            })
        return results

    def clear_cache(self):
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                try:
                    if os.path.isdir(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        self.cache_queue.clear()
        log_operation(self.username, "CACHE_CLEAR", None, "SUCCESS")
        return "Cache cleared."
