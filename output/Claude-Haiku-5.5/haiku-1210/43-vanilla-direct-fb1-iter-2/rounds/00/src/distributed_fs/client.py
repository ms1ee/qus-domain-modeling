"""Client: session handling plus a local FIFO file cache."""

import os
import shutil
from collections import deque

from distributed_fs import oplog, permissions, registry
from distributed_fs.errors import FileNotFound, FSError, NotLoggedIn
from distributed_fs.paths import CLIENTS_DIR
from distributed_fs.permissions import OP_READ

_client_counter = 0


class Client:
    def __init__(self, proxy):
        global _client_counter
        self.proxy = proxy
        self.system_config = proxy.system_config
        self.cache_size = max(0, int(self.system_config.get("cache_size", 5)))
        pid = os.getpid()
        seq = _client_counter
        _client_counter += 1
        self.client_id = f"client_{pid}" if seq == 0 else f"client_{pid}_{seq}"
        self.client_dir = os.path.join(CLIENTS_DIR, self.client_id)
        self.cache_dir = os.path.join(self.client_dir, "cache")
        self.session_id = None
        self.username = None
        self.cache_queue = deque()  # cached file names, oldest first
        self._versions = {}

    # ------------------------------------------------------------ helpers

    @property
    def is_logged_in(self):
        return self.session_id is not None

    def _require_session(self):
        if self.session_id is None:
            raise NotLoggedIn("Not logged in. Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _evict(self, file_name):
        try:
            self.cache_queue.remove(file_name)
        except ValueError:
            pass
        self._versions.pop(file_name, None)
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _store(self, file_name, content, version):
        if not registry.is_valid_file_name(file_name):
            return
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
            while len(self.cache_queue) > self.cache_size:
                self._evict(self.cache_queue[0])
        self._versions[file_name] = version

    def _try_cache_hit(self, file_name):
        try:
            file_id, meta = permissions.authorize(self.username, file_name, OP_READ)
        except FileNotFound:
            self._evict(file_name)
            raise
        if meta.get("version") != self._versions.get(file_name):
            self._evict(file_name)
            return None
        try:
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as fh:
                text = fh.read()
        except OSError:
            self._evict(file_name)
            return None
        oplog.log_operation(self.username, "CACHE_HIT", file_name, "SUCCESS",
                            client=self.client_id, file_id=file_id)
        return text

    def _release(self):
        self.clear_cache()
        shutil.rmtree(self.client_dir, ignore_errors=True)
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------ session

    def login(self, username, password):
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        session_id = self.proxy.login(username, password, self.client_id)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        self._require_session()
        try:
            self.proxy.logout(self.session_id)
        except NotLoggedIn:
            pass
        self._release()

    def close(self):
        """Clean up on exit: log out if needed and remove client temp data."""
        if self.session_id is not None:
            try:
                self.logout()
            except FSError:
                pass
        shutil.rmtree(self.client_dir, ignore_errors=True)

    # ------------------------------------------------------------ files

    def read_file(self, file_name):
        self._require_session()
        if file_name in self.cache_queue:
            cached = self._try_cache_hit(file_name)
            if cached is not None:
                return cached
        content = self.proxy.read_file(self.session_id, file_name)
        _, meta = registry.resolve_file(self.username, file_name)
        self._store(file_name, content, meta.get("version") if meta else None)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        self.proxy.write_file(self.session_id, file_name, content)
        _, meta = registry.resolve_file(self.username, file_name)
        if meta is not None:
            self._store(file_name, content, meta.get("version"))

    def create_file(self, file_name, permission):
        self._require_session()
        self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self._require_session()
        self.proxy.delete_file(self.session_id, file_name)
        self._evict(file_name)

    def search(self, keyword):
        self._require_session()
        cache_hits = [n for n in self.cache_queue if keyword.lower() in n.lower()]
        storage_hits = self.proxy.search(self.session_id, keyword)
        return {"cache": cache_hits, "storage": storage_hits}

    def list_files(self, target_user=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, target_user)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._evict(name)
        self.cache_queue.clear()
        self._versions.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)

    # ------------------------------------------------------------ system

    def integrity(self):
        return self.proxy.integrity_check(self.session_id)

    def status(self):
        return self.proxy.status()
