"""Client: local per-client cache plus a thin wrapper around the proxy.

The cache directory is clients/client{id}/cache/. Cached files are stored as
cache_dir/<file_name>; cache_queue keeps the cached names oldest first and
the oldest entry is evicted when the cache is full (FIFO replacement).
"""

from collections import deque
from pathlib import Path

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.oplog import log_operation


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_dir = None
        self.cache_size = int(proxy.system_config["cache_size"])
        self.cache_queue = deque()
        self.last_read_source = None
        self.cache_hits = 0
        self.cache_misses = 0

    # ----------------------------------------------------------- session
    def attach(self, session_id, username, client_id):
        self.session_id = session_id
        self.username = username
        self.client_id = client_id
        self.cache_dir = CLIENTS_DIR / f"client{client_id}" / "cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._clear_local()

    def detach(self):
        self._clear_local()
        self.session_id = None
        self.username = None
        self.client_id = None
        self.cache_dir = None

    # ------------------------------------------------------------- cache
    def _cache_path(self, file_name):
        return Path(self.cache_dir) / file_name

    def _evict(self, file_name):
        if self.cache_dir is None:
            return
        try:
            self._cache_path(file_name).unlink()
        except OSError:
            pass

    def _clear_local(self):
        if self.cache_dir is not None and Path(self.cache_dir).is_dir():
            for child in Path(self.cache_dir).iterdir():
                try:
                    if child.is_file():
                        child.unlink()
                except OSError:
                    pass
        self.cache_queue.clear()

    def clear_cache(self):
        """Remove every locally cached file. Returns the number of files removed."""
        count = len(self.cache_queue)
        self._clear_local()
        return count

    def _cache_put(self, file_name, content):
        if self.cache_dir is None or self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        while self.cache_queue and len(self.cache_queue) >= self.cache_size:
            self._evict(self.cache_queue.popleft())
        path = self._cache_path(file_name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        self.cache_queue.append(file_name)

    def _cache_remove(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._evict(file_name)

    # ------------------------------------------------------- file ops
    def read_file(self, file_name):
        """Return file content, preferring the local cache."""
        if self.cache_dir is not None and file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if path.is_file():
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.cache_hits += 1
                self.last_read_source = "cache"
                log_operation(self.username, "CACHE_HIT", file_name, "HIT",
                              f"client{self.client_id}")
                return content

        self.cache_misses += 1
        log_operation(self.username, "CACHE_MISS", file_name, "MISS",
                      f"client{self.client_id}")
        content = self.proxy.read_file(self.session_id, file_name)
        self.last_read_source = "server"
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        result = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)
        return result

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        result = self.proxy.delete_file(self.session_id, file_name)
        self._cache_remove(file_name)
        return result

    def search(self, keyword):
        results = self.proxy.search(self.session_id, keyword)
        needle = keyword.lower()
        cached = [name for name in self.cache_queue if needle in name.lower()]
        known = set()
        for item in results:
            item["cached"] = item["name"] in cached
            known.add(item["name"])
        for name in cached:
            if name not in known:
                results.append({
                    "file_id": None,
                    "name": name,
                    "owner": "-",
                    "permission": "-",
                    "locations": [],
                    "cached": True,
                })
        return results

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)
