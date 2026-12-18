"""Client process: local cache plus access to the proxy server."""
import os
import shutil
from collections import deque

from distributed_fs import oplog, paths, permissions
from distributed_fs.errors import FSError, PermissionDenied
from distributed_fs.storage import Storage


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        proxy_config = getattr(proxy, "system_config", None) or {}
        self.cache_size = int(proxy_config.get("cache_size", 10))
        self.process_id = os.getpid()
        self.client_id = str(self.process_id)
        self.session_id = None
        self.username = None
        self.cache_dir = paths.client_cache_dir(self.client_id)
        self.cache_queue = deque()          # cached file names, oldest first
        self._cache_meta = {}               # file_name -> {identifier, version}
        self.cache_hits = 0
        self.cache_misses = 0
        self.last_info = {}
        self._storage = Storage()
        os.makedirs(self.cache_dir, exist_ok=True)

    # ----- connection -----------------------------------------------------
    def login(self, username, password):
        self.session_id = self.proxy.login(self.client_id, username, password)
        self.username = username
        return self.session_id

    def logout(self):
        if self.session_id is None:
            return
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None
            self.clear_cache()

    def close(self):
        try:
            if self.session_id is not None:
                self.logout()
        except FSError:
            pass
        self.clear_cache()
        shutil.rmtree(paths.client_root_dir(self.client_id), ignore_errors=True)

    # ----- cache helpers --------------------------------------------------
    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _resolve(self, file_name):
        if not self.username:
            return None
        return self._storage.resolve(self.username, file_name)

    def _entry(self, identifier):
        if identifier is None:
            return None
        return self._storage.get_entry(identifier)

    def _cache_store(self, file_name, content, identifier, version):
        os.makedirs(self.cache_dir, exist_ok=True)
        path = self._cache_path(file_name)
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)

        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self.cache_queue.append(file_name)
        self._cache_meta[file_name] = {"identifier": identifier, "version": version}

        # Simple FIFO-style replacement: evict the oldest entries beyond capacity.
        while len(self.cache_queue) > max(self.cache_size, 0):
            victim = self.cache_queue.popleft()
            self._cache_meta.pop(victim, None)
            self._remove_cache_file(victim)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop_cache(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._cache_meta.pop(file_name, None)
        self._remove_cache_file(file_name)

    def _touch(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
            self.cache_queue.append(file_name)

    def _cache_valid(self, file_name, meta, identifier, entry):
        if meta.get("identifier") != identifier:
            return False
        current_version = entry.get("version") if entry else None
        if meta.get("version") != current_version:
            return False
        return os.path.isfile(self._cache_path(file_name))

    # ----- file operations ------------------------------------------------
    def read_file(self, file_name):
        identifier = self._resolve(file_name)
        entry = self._entry(identifier)
        meta = self._cache_meta.get(file_name)

        if meta is not None and self._cache_valid(file_name, meta, identifier, entry):
            level = None
            owner = None
            if identifier is not None and entry is not None:
                owner = entry.get("owner")
                level = permissions.get_level(identifier) or "private"
                if not permissions.verify(self.username, "read", identifier, owner, level):
                    raise PermissionDenied()
            try:
                with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except OSError:
                content = None
            if content is not None:
                self.cache_hits += 1
                self._touch(file_name)
                meta["hits"] = meta.get("hits", 0) + 1
                oplog.log_operation(self.username, "CACHE_HIT", identifier or file_name,
                                    level or "-", "HIT")
                self.last_info = {
                    "identifier": identifier,
                    "owner": owner,
                    "permission": level,
                    "size": len(content.encode("utf-8")),
                    "source": "cache",
                }
                return content
            self._drop_cache(file_name)

        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)

        identifier = self._resolve(file_name)
        entry = self._entry(identifier)
        self._cache_store(file_name, content, identifier, entry.get("version") if entry else None)

        level = None
        owner = None
        if entry is not None:
            owner = entry.get("owner")
            level = permissions.get_level(identifier) or "private"
        self.last_info = {
            "identifier": identifier,
            "owner": owner,
            "permission": level,
            "size": len(content.encode("utf-8")),
            "source": "server",
        }
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        identifier = self._resolve(file_name)
        entry = self._entry(identifier)
        self._cache_store(file_name, content, identifier, entry.get("version") if entry else None)

    def create_file(self, file_name, permission):
        return self.proxy.create_file(self.session_id, file_name, permission)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._drop_cache(file_name)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_cache_file(name)
        try:
            if os.path.isdir(self.cache_dir):
                for entry in os.listdir(self.cache_dir):
                    full = os.path.join(self.cache_dir, entry)
                    if os.path.isfile(full):
                        try:
                            os.remove(full)
                        except OSError:
                            pass
        except OSError:
            pass
        self.cache_queue.clear()
        self._cache_meta.clear()
        oplog.log_operation(self.username or "-", "CLEAR_CACHE", "-", "-", "SUCCESS")

    @property
    def hit_rate(self):
        total = self.cache_hits + self.cache_misses
        return (self.cache_hits / total) if total else 0.0
