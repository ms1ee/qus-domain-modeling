"""Client process: local FIFO cache and forwarding of requests to the proxy."""

import os
import shutil
import uuid
from collections import deque

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.concurrency import current_client_id
from distributed_fs.logger import log_event


def _read_cache_size(proxy):
    """Read cache_size from proxy.system_config, defaulting to 5 when absent or invalid."""
    config = getattr(proxy, "system_config", None)
    value = 5
    if isinstance(config, dict) and "cache_size" in config:
        value = config["cache_size"]
    try:
        return int(value)
    except (TypeError, ValueError):
        return 5


class Client:
    """A client process with its own cache at clients/client_<PID>_<token>/cache/.

    Each Client instance owns a distinct cache directory so that multiple clients
    in the same process never share or inherit each other's cached files.
    """

    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = f"{current_client_id()}_{uuid.uuid4().hex[:8]}"
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = _read_cache_size(proxy)
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
        except OSError:
            pass

    def attach(self, session_id, username):
        self.session_id = session_id
        self.username = username

    # ------------------------------------------------------------------ cache

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        """Store content in the cache using FIFO replacement."""
        if self.cache_size <= 0:
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        if file_name not in self.cache_queue:
            while len(self.cache_queue) >= self.cache_size:
                oldest = self.cache_queue.popleft()
                self._remove_cache_file(oldest)
            self.cache_queue.append(file_name)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def _cache_discard(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def clear_cache(self):
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        os.makedirs(self.cache_dir, exist_ok=True)
        self.cache_queue.clear()
        log_event(self.username, "CLEAR_CACHE", None, "success")

    # -------------------------------------------------------------- file ops

    def read_file(self, file_name):
        """Return file content, serving from the local cache when possible."""
        if file_name in self.cache_queue:
            path = self._cache_path(file_name)
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
                self.cache_hits += 1
                log_event(self.username, "CACHE_HIT", file_name, "hit")
                return content
            self.cache_queue.remove(file_name)

        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        log_event(self.username, "CACHE_MISS", file_name, "miss")
        self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._cache_put(file_name, content)

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._cache_discard(file_name)

    def search(self, keyword):
        """Search local cache and all storage server locations."""
        kw = keyword.lower()
        cached_names = list(self.cache_queue)
        remote = self.proxy.search_files(self.session_id, keyword)
        remote_names = {entry["file_name"] for entry in remote}
        results = []
        for name in cached_names:
            if kw in name.lower() and name not in remote_names:
                results.append({"file_name": name, "owner": "-", "match": "cache",
                                "locations": ["cache"]})
        for entry in remote:
            if entry["file_name"] in cached_names:
                entry["locations"] = ["cache"] + list(entry["locations"])
            results.append(entry)
        return results

    def list_files(self):
        return self.proxy.list_files(self.session_id)

    def logout(self):
        """Log out and remove this client's cache and temporary resources."""
        try:
            if self.session_id is not None:
                self.proxy.logout(self.session_id)
        finally:
            shutil.rmtree(os.path.dirname(self.cache_dir), ignore_errors=True)
            self.cache_queue.clear()
            self.session_id = None
            self.username = None
