"""Client side: session handling, FIFO local cache (clients/client_<PID>/cache/)."""

import os
import shutil

from distributed_fs import paths
from distributed_fs.logger import log_event


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(paths.CLIENTS_DIR, "client_%d" % os.getpid(), "cache")
        self.cache_queue = []  # cached file names, oldest first

    # ---------------------------------------------------------- session
    def is_logged_in(self):
        return self.session_id is not None

    def login(self, username, password):
        if self.session_id is not None:
            return "Already logged in as %s." % self.username
        session_id, message = self.proxy.login(username, password)
        if session_id is None:
            return message
        self.session_id = session_id
        self.username = username
        self._clear_cache()
        return message

    def logout(self):
        if self.session_id is None:
            return "Not logged in."
        self.proxy.logout(self.session_id)
        self._clear_cache()
        self.session_id = None
        self.username = None
        return "Logged out."

    # ---------------------------------------------------------- cache
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        elif len(self.cache_queue) >= self.cache_size:
            oldest = self.cache_queue.pop(0)  # FIFO replacement
            try:
                os.remove(self._cache_path(oldest))
            except OSError:
                pass
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _clear_cache(self):
        self.cache_queue = []
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        try:
            os.rmdir(os.path.dirname(self.cache_dir))
        except OSError:
            pass

    def clear_cache(self):
        self._clear_cache()
        return "Cache cleared."

    # ---------------------------------------------------------- file ops
    def read_file(self, file_name):
        """Return the file content, using the local cache when possible."""
        if file_name in self.cache_queue:
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                log_event(self.username, "CACHE_HIT", target=file_name, result="HIT")
                return content
            except OSError:
                self.cache_queue.remove(file_name)
        log_event(self.username, "CACHE_MISS", target=file_name, result="MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)  # keep local copy up to date
        return message

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        message = self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)
        return message

    def search(self, keyword):
        needle = keyword.lower()
        local = [name for name in self.cache_queue if needle in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return {"cache": local, "storage": remote}

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def integrity_check(self):
        return self.proxy.integrity_check(self.session_id)
