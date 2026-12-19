"""Client: session handling and a local per-client file cache."""

import itertools
import os
import shutil
import threading
import uuid
from collections import deque

from distributed_fs import auth, permissions, storage
from distributed_fs.common import CLIENTS_DIR, FSError, make_file_id
from distributed_fs.oplog import log_operation

_instance_counter = itertools.count(1)
_counter_lock = threading.Lock()


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.client_pid = os.getpid()
        with _counter_lock:
            seq = next(_instance_counter)
        # The first client of a process uses clients/client_{PID}/cache/; further
        # clients in the same process get their own directory so caches never collide.
        self.client_id = f"client_{self.client_pid}" if seq == 1 else f"client_{self.client_pid}_{seq}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_queue = deque()
        self.cache_hits = 0
        self.cache_misses = 0
        self._lock = threading.RLock()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ------------------------------------------------------------ cache helpers
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _cache_put(self, file_name, content):
        """Atomically store content in the cache and enforce the capacity limit."""
        os.makedirs(self.cache_dir, exist_ok=True)
        path = self._cache_path(file_name)
        tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        limit = max(self.cache_size, 0)
        while len(self.cache_queue) > limit:
            victim = self.cache_queue.popleft()
            self._remove_cache_file(victim)

    def _drop_cache(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_cache_file(file_name)

    def clear_cache(self):
        with self._lock:
            while self.cache_queue:
                self._remove_cache_file(self.cache_queue.popleft())
            if os.path.isdir(self.cache_dir):
                for entry in os.listdir(self.cache_dir):
                    try:
                        os.remove(os.path.join(self.cache_dir, entry))
                    except OSError:
                        pass

    def cache_hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0

    def _cache_access_allowed(self, file_name):
        """Local permission check for a cache hit (does not call the proxy).

        Without a valid session no check is possible here and the cached copy
        belongs to this client (cleared on logout), so it is served.
        """
        session = auth.get_session(self.session_id)
        if session is None:
            return True
        user = session["username"]
        files = storage.load_metadata()["files"]
        meta = files.get(make_file_id(user, file_name))
        if meta is None:
            others = sorted(
                (m for m in files.values() if m["name"] == file_name and m["owner"] != user),
                key=lambda m: m["file_id"],
            )
            meta = others[0] if others else None
        if meta is None:
            return False
        allowed, level = permissions.evaluate(user, meta["owner"], meta["file_id"], "read")
        log_operation(user, "PERMISSION_CHECK", meta["file_id"],
                      "GRANTED" if allowed else "DENIED",
                      operation="read", permission=level)
        return allowed

    def _try_cache_hit(self, file_name):
        """Return cached content when valid, otherwise None."""
        if file_name not in self.cache_queue:
            return None
        try:
            if not self._cache_access_allowed(file_name):
                self._drop_cache(file_name)
                return None
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                content = handle.read()
        except (FSError, OSError):
            self._drop_cache(file_name)
            return None
        self.cache_hits += 1
        log_operation(self.username or "-", "CACHE_HIT", file_name, "HIT",
                      client=self.client_id)
        return content

    # ----------------------------------------------------------------- session
    def login(self, username, password):
        if self.session_id:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if not self.session_id:
            raise FSError("Please login first.")
        self.proxy.logout(self.session_id)
        self.clear_cache()
        shutil.rmtree(os.path.join(CLIENTS_DIR, self.client_id), ignore_errors=True)
        self.session_id = None
        self.username = None

    # --------------------------------------------------------------- file ops
    def create_file(self, file_name, permission="private"):
        self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        """Serve from the local cache on a hit; otherwise fetch via the proxy."""
        with self._lock:
            cached = self._try_cache_hit(file_name)
            if cached is not None:
                return cached
            self.cache_misses += 1
        log_operation(self.username or "-", "CACHE_MISS", file_name, "MISS",
                      client=self.client_id)
        content = self.proxy.read_file(self.session_id, file_name)
        with self._lock:
            self._cache_put(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        with self._lock:
            self._cache_put(file_name, content)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        with self._lock:
            self._drop_cache(file_name)

    def search(self, keyword):
        local = [name for name in list(self.cache_queue) if keyword.lower() in name.lower()]
        remote = self.proxy.search_files(self.session_id, keyword)
        return {"local": local, "remote": remote}

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    # ----------------------------------------------------------- system ops
    def integrity(self):
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        return self.proxy.status(self.session_id)

    def config(self):
        return self.proxy.get_config()
