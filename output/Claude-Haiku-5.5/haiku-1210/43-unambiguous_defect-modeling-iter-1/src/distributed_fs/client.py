"""Client process: local cache of recently accessed files."""

import os
import shutil

from distributed_fs.paths import current_client_id, client_cache_dir
from distributed_fs.oplog import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = max(0, int(proxy.system_config["cache_size"]))
        self.process_id = os.getpid()
        self.client_id = current_client_id()
        self.session_id = None
        self.username = None
        self.cache_dir = client_cache_dir(self.client_id)
        self.cache_queue = []  # cached file names, oldest first (LRU order)
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_source = None
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----- session -----------------------------------------------------
    def attach_session(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def detach_session(self):
        self.session_id = None
        self.username = None

    # ----- cache internals ---------------------------------------------
    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _touch(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)

    def _remove_file(self, file_name):
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self._touch(file_name)
        while len(self.cache_queue) > self.cache_size:
            victim = self.cache_queue.pop(0)
            self._remove_file(victim)

    # ----- public cache API --------------------------------------------
    def read_file(self, file_name):
        path = self._path(file_name)
        if file_name in self.cache_queue and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self._touch(file_name)
            self.cache_hits += 1
            self.last_source = "cache"
            log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                          f"client={self.client_id}")
            return content

        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self.last_source = "server"
        self._store(file_name, content)
        return content

    def write_through(self, file_name, content):
        """Update the local cache copy after a successful write."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_file(file_name)

    def clear_cache(self):
        count = len(self.cache_queue)
        for name in list(self.cache_queue):
            self._remove_file(name)
        self.cache_queue = []
        if os.path.isdir(self.cache_dir):
            for entry in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, entry)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        return count

    def search_cache(self, keyword):
        kw = keyword.lower()
        return [name for name in self.cache_queue if kw in name.lower()]

    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total else 0.0

    def shutdown(self):
        """Release local resources on disconnect."""
        self.clear_cache()
        shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
