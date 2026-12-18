"""Client: local FIFO cache per client process, delegating everything else to the proxy."""
import collections
import os
import shutil

from distributed_fs import settings
from distributed_fs.logger import log_event


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.cache_size = int(proxy.system_config["cache_size"])
        self.client_id = f"client_{os.getpid()}"
        self.client_dir = os.path.join(settings.CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = collections.deque()

    # ----------------------------------------------------------- session state
    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    def detach(self):
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------------ cache
    def _path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._path(file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                victim = self.cache_queue.popleft()
                self._remove_cache_file(victim)
                log_event(self.username or "-", "CACHE_EVICT", target=victim, result="EVICTED")
            self.cache_queue.append(file_name)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)

    def read_file(self, file_name):
        """Return file content, served from the local cache when possible."""
        user = self.username or "-"
        if file_name in self.cache_queue:
            path = self._path(file_name)
            content = None
            if os.path.isfile(path):
                try:
                    with open(path, "r", encoding="utf-8", newline="") as fh:
                        content = fh.read()
                except OSError:
                    content = None
            if content is not None:
                log_event(user, "CACHE_HIT", target=file_name, result="HIT")
                log_event(user, "READ_FILE", target=file_name, result="SUCCESS",
                          detail="source=cache")
                return content
            self.cache_queue.remove(file_name)
        log_event(user, "CACHE_MISS", target=file_name, result="MISS")
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        """Write through the proxy, then refresh the local cache copy."""
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def invalidate(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def cached_files(self):
        return list(self.cache_queue)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    def destroy(self):
        """Release all client-side resources (cache and temporary directory)."""
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)
        self.detach()
