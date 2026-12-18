"""Client: local FIFO file cache on top of the proxy."""
import itertools
import os
import shutil

from distributed_fs.config import CLIENTS_DIR
from distributed_fs.errors import FSError
from distributed_fs.oplog import log_operation
from distributed_fs.utils import atomic_write_bytes

DEFAULT_CACHE_SIZE = 5
_instance_counter = itertools.count()


def _cache_name(file_name):
    """Accept any single, safe path component as a cache entry name."""
    if (not isinstance(file_name, str) or not file_name
            or file_name in (".", "..")
            or "/" in file_name or "\\" in file_name or os.sep in file_name
            or "\x00" in file_name):
        raise FSError("Invalid file name.")
    return file_name


def _to_bytes(content):
    if isinstance(content, bytes):
        return content
    return str(content).encode("utf-8")


def _to_text(content):
    if isinstance(content, bytes):
        return content.decode("utf-8", errors="replace")
    return str(content)


def _log(user, client_id, operation, target, result):
    """Audit logging must never break a file operation."""
    try:
        log_operation(user, client_id, operation, target, result)
    except OSError:
        pass


class Client:
    """One client. Caches up to ``cache_size`` files with FIFO eviction.

    Every Client instance owns a private cache directory so that independent
    clients never share or evict each other's cached copies. The FIFO queue is
    the authority on what is cached; disk I/O for cache files is best-effort.
    """

    def __init__(self, proxy):
        self.proxy = proxy
        try:
            self.cache_size = int(proxy.system_config["cache_size"])
        except (KeyError, TypeError, ValueError):
            self.cache_size = DEFAULT_CACHE_SIZE
        self.session_id = None
        self.username = None
        self.client_id = None
        index = next(_instance_counter)
        suffix = "" if index == 0 else f"_{index}"
        self.client_dir = CLIENTS_DIR / f"client_{os.getpid()}{suffix}"
        self.cache_dir = self.client_dir / "cache"
        # Cached file names, oldest first.
        self.cache_queue = []
        self.hits = 0
        self.misses = 0
        try:
            shutil.rmtree(self.cache_dir, ignore_errors=True)
        except OSError:
            pass

    @property
    def logged_in(self):
        return self.session_id is not None

    def attach(self, session_id, username, client_id=None):
        self.session_id = session_id
        self.username = username
        self.client_id = client_id

    def read_file(self, file_name):
        _cache_name(file_name)
        if file_name in self.cache_queue:
            content = self._load_cached(file_name)
            if content is not None:
                self.hits += 1
                _log(self.username, self.client_id, "CACHE_HIT", file_name, "SUCCESS")
                return content
            self._forget(file_name)
        content = _to_text(self.proxy.read_file(self.session_id, file_name))
        self.misses += 1
        _log(self.username, self.client_id, "CACHE_MISS", file_name, "SUCCESS")
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        _cache_name(file_name)
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, _to_text(content))

    def delete_file(self, file_name):
        _cache_name(file_name)
        self.proxy.delete_file(self.session_id, file_name)
        self._forget(file_name)

    def search_local(self, keyword):
        needle = keyword.lower()
        return [name for name in self.cache_queue if needle in name.lower()]

    def clear_cache(self):
        self.cache_queue.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        _log(self.username, self.client_id, "CLEAR_CACHE", None, "SUCCESS")

    def detach(self):
        """Release cache and temporary resources when disconnecting."""
        self.cache_queue.clear()
        shutil.rmtree(self.client_dir, ignore_errors=True)
        self.session_id = None
        self.username = None
        self.client_id = None

    def _load_cached(self, file_name):
        try:
            return (self.cache_dir / file_name).read_bytes().decode("utf-8", errors="replace")
        except OSError:
            return None

    def _store(self, file_name, content):
        if self.cache_size <= 0:
            return
        if file_name in self.cache_queue:
            # Already cached: refresh content in place, keep FIFO position.
            try:
                atomic_write_bytes(self.cache_dir / file_name, _to_bytes(content))
            except OSError:
                pass
            return
        try:
            atomic_write_bytes(self.cache_dir / file_name, _to_bytes(content))
        except OSError:
            pass
        self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.pop(0)
            try:
                os.remove(self.cache_dir / oldest)
            except OSError:
                pass

    def _forget(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        try:
            os.remove(self.cache_dir / file_name)
        except OSError:
            pass
