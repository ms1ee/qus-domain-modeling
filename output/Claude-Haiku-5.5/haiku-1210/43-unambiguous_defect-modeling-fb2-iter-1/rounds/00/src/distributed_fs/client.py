"""Client process: local cache placed in front of the proxy."""

import collections
import os
import shutil

from distributed_fs import config, logger, permissions, storage


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.process_id = os.getpid()
        self.client_id = f"client_{self.process_id}"
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_dir = os.path.join(config.CLIENTS_DIR, self.client_id, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = collections.deque()   # cached file names, oldest first
        self.cache_index = {}                    # file name -> version when cached
        self.last_source = None

    # ----- session -----

    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def on_logout(self):
        self.clear_cache()
        self.session_id = None
        self.username = None

    def shutdown(self):
        """Release resources and temporary files of this client process."""
        self.on_logout()
        shutil.rmtree(os.path.join(config.CLIENTS_DIR, self.client_id), ignore_errors=True)

    # ----- reads -----

    def read_file(self, file_name):
        """Return file content, serving it from the local cache when the cached copy is still valid."""
        version = storage.name_version(file_name)
        if file_name in self.cache_index and self.cache_index[file_name] == version and self._may_read(file_name):
            content = self._read_cached(file_name)
            if content is not None:
                self.last_source = "cache"
                logger.log_operation(self.username, self.client_id, "CACHE_HIT", file_name, "-", "HIT")
                return content
            self._drop(file_name)
        content = self.proxy.read_file(self.session_id, file_name)
        self.last_source = "server"
        logger.log_operation(self.username, self.client_id, "CACHE_MISS", file_name, "-", "MISS")
        self._store(file_name, content, version)
        return content

    def _may_read(self, file_name):
        if not self.username:
            return True
        found = storage.find_file(file_name, self.username)
        if found is None:
            return True
        owner, ident = found
        return permissions.check(self.username, owner, ident, "read", self.client_id)

    # ----- writes and deletes keep the cache coherent -----

    def on_write(self, file_name, content):
        self._store(file_name, content, storage.name_version(file_name))

    def on_delete(self, file_name):
        self._drop(file_name)

    def cached_matches(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        self.cache_queue.clear()
        self.cache_index.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    # ----- internal cache management -----

    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _read_cached(self, file_name):
        try:
            with open(self._path(file_name), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            return None

    def _store(self, file_name, content, version):
        if self.cache_size <= 0:
            return
        if file_name not in self.cache_index:
            while len(self.cache_queue) >= self.cache_size:
                self._drop(self.cache_queue[0])
            self.cache_queue.append(file_name)
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(self._path(file_name), "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
        except OSError:
            self._drop(file_name)
            return
        self.cache_index[file_name] = version

    def _drop(self, file_name):
        try:
            self.cache_queue.remove(file_name)
        except ValueError:
            pass
        self.cache_index.pop(file_name, None)
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass
