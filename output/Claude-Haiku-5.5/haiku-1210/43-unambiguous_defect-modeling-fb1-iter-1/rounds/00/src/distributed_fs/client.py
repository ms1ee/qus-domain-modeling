"""Client endpoint with a local file cache stored in clients/client_<pid>/cache/."""

import os

from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.process_id = os.getpid()
        self.client_id = f"client_{self.process_id}"
        self.session_id = None
        self.username = None
        self.connection_status = "disconnected"
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = []  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------------
    # session binding
    # ------------------------------------------------------------------
    def bind_session(self, session_id, username):
        self.session_id = session_id
        self.username = username
        self.connection_status = "connected"

    def unbind(self):
        self.session_id = None
        self.username = None
        self.connection_status = "disconnected"

    # ------------------------------------------------------------------
    # cache helpers
    # ------------------------------------------------------------------
    def _user(self):
        return self.username or "-"

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def is_cached(self, file_name):
        return file_name in self.cache_queue and os.path.isfile(self._cache_path(file_name))

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            evicted = self.cache_queue.pop(0)
            self._remove_cache_file(evicted)
            log_operation(self._user(), "CACHE_EVICT", evicted, "-", "capacity limit reached")

    # ------------------------------------------------------------------
    # public operations
    # ------------------------------------------------------------------
    def read_file(self, file_name):
        """Return file content. Cache hits are served locally; misses go through the proxy."""
        if self.is_cached(file_name):
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)
            self.cache_hits += 1
            log_operation(self._user(), "CACHE_HIT", file_name, "-", "served from local cache")
            return content

        self.cache_misses += 1
        log_operation(self._user(), "CACHE_MISS", file_name, "-", "fetched from proxy")
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def update_cache(self, file_name, content):
        """Refresh the local copy after a write performed by this client."""
        self._store(file_name, content)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def _wipe_files(self):
        count = 0
        if os.path.isdir(self.cache_dir):
            for name in os.listdir(self.cache_dir):
                path = os.path.join(self.cache_dir, name)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                        count += 1
                    except OSError:
                        pass
        self.cache_queue.clear()
        return count

    def clear_cache(self):
        count = self._wipe_files()
        log_operation(self._user(), "CLEAR_CACHE", "-", "-", f"removed {count} entries")
        return count

    def shutdown(self):
        """Release local resources when the client disconnects or exits."""
        self._wipe_files()
        for path in (self.cache_dir, self.client_dir):
            try:
                os.rmdir(path)
            except OSError:
                pass
