"""Client: per-process local cache plus a thin wrapper over the proxy."""

import hashlib
import os
import shutil
from collections import deque

from distributed_fs import catalog, oplog, permissions, settings
from distributed_fs.errors import FSError


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


class Client:
    def __init__(self, proxy):
        self.proxy = proxy
        self.session_id = None
        self.username = None
        self.client_id = "client_%d" % os.getpid()
        self.cache_dir = os.path.join(settings.CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = int(proxy.system_config.get("cache_size", 5))
        self.cache_queue = deque()          # cached file names, oldest first
        self._checksums = {}                # cached file name -> sha256 of content
        self.cache_hits = 0
        self.cache_misses = 0

    # ------------------------------------------------------------ helpers

    def _require_session(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _remove_cache_file(self, file_name):
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _drop(self, file_name):
        try:
            self.cache_queue.remove(file_name)
        except ValueError:
            pass
        self._checksums.pop(file_name, None)
        self._remove_cache_file(file_name)

    def _cache_store(self, file_name, content):
        if self.cache_size <= 0:
            return
        data = content.encode("utf-8")
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(self._cache_path(file_name), "wb") as handle:
                handle.write(data)
        except OSError:
            return
        if file_name in self._checksums:
            try:
                self.cache_queue.remove(file_name)
            except ValueError:
                pass
        self.cache_queue.append(file_name)
        self._checksums[file_name] = _sha256(data)
        while len(self.cache_queue) > self.cache_size:
            victim = self.cache_queue.popleft()
            self._checksums.pop(victim, None)
            self._remove_cache_file(victim)

    def _cache_lookup(self, file_name):
        """Return cached content if it is valid for this user, else None.

        Permission is verified against the file the user resolves to, and the
        cached copy is only used if its checksum matches that file's record.
        """
        if file_name not in self._checksums:
            return None
        try:
            file_id, record = catalog.resolve(self.username, file_name)
        except FSError:
            self._drop(file_name)
            return None
        permissions.check_access(self.username, record["owner"], file_id,
                                 record["permission"], permissions.OP_READ)
        expected = self._checksums[file_name]
        if record.get("checksum") != expected:
            self._drop(file_name)
            return None
        try:
            with open(self._cache_path(file_name), "rb") as handle:
                data = handle.read()
        except OSError:
            self._drop(file_name)
            return None
        if _sha256(data) != expected:
            self._drop(file_name)
            return None
        oplog.log_operation(self.username, "CACHE_HIT", file_id, "HIT",
                            "client=%s" % self.client_id)
        return data.decode("utf-8", errors="replace")

    # ------------------------------------------------------------ session

    def login(self, username, password):
        if self.session_id:
            raise FSError("Already logged in. Please logout first.")
        self.session_id = self.proxy.login(username, password)
        self.username = username

    def logout(self):
        self._require_session()
        try:
            self.proxy.logout(self.session_id)
        finally:
            self.session_id = None
            self.username = None

    # ------------------------------------------------------------ files

    def create_file(self, file_name, permission):
        self._require_session()
        return self.proxy.create_file(self.session_id, file_name, permission)

    def read_file(self, file_name):
        self._require_session()
        content = self._cache_lookup(file_name)
        if content is not None:
            self.cache_hits += 1
            return content
        self.cache_misses += 1
        content = self.proxy.read_file(self.session_id, file_name)
        self._cache_store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self._require_session()
        message = self.proxy.write_file(self.session_id, file_name, content)
        self._cache_store(file_name, content)
        return message

    def delete_file(self, file_name):
        self._require_session()
        message = self.proxy.delete_file(self.session_id, file_name)
        self._drop(file_name)
        return message

    def search_files(self, keyword):
        self._require_session()
        return self.proxy.search_files(self.session_id, keyword)

    def search_cache(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def list_files(self, owner=None):
        self._require_session()
        return self.proxy.list_files(self.session_id, owner)

    def integrity_check(self):
        self._require_session()
        return self.proxy.integrity_check(self.session_id)

    def system_status(self):
        return self.proxy.system_status()

    # ------------------------------------------------------------ cache

    def cached_files(self):
        return list(self.cache_queue)

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._drop(name)
        self.cache_queue.clear()
        self._checksums.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
