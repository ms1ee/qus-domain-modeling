"""Client: local cache management on top of a Proxy."""
import os

from .errors import ValidationError
from .logger import log_operation
from .paths import CLIENTS_DIR
from .permissions import validate_file_name


class Client:
    def __init__(self, proxy):
        settings = proxy.system_config
        self.proxy = proxy
        self.client_id = f"client_{os.getpid()}"
        self.session_id = None
        self.username = None
        self.cache_dir = os.path.join(CLIENTS_DIR, self.client_id, "cache")
        self.cache_size = max(0, int(settings.get("cache_size", 5)))
        self.cache_queue = []  # cached file names, oldest first
        self.cache_hits = 0
        self.cache_misses = 0

    def _user(self):
        return self.username or "-"

    def _cache_path(self, file_name):
        return os.path.join(self.cache_dir, file_name)

    def _cacheable(self, file_name):
        try:
            validate_file_name(file_name)
        except ValidationError:
            return False
        return True

    def _remove_entry(self, file_name):
        if not self._cacheable(file_name):
            return
        try:
            os.remove(self._cache_path(file_name))
        except OSError:
            pass

    def _read_cache(self, file_name):
        if file_name not in self.cache_queue or not self._cacheable(file_name):
            return None
        try:
            with open(self._cache_path(file_name), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except OSError:
            self.cache_queue.remove(file_name)
            return None

    def _store(self, file_name, content):
        if self.cache_size <= 0 or not self._cacheable(file_name):
            return
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(self._cache_path(file_name), "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
        except OSError:
            return
        if file_name not in self.cache_queue:
            self.cache_queue.append(file_name)
        while len(self.cache_queue) > self.cache_size:
            oldest = self.cache_queue.pop(0)
            self._remove_entry(oldest)

    def _evict(self, file_name):
        if file_name in self.cache_queue:
            self.cache_queue.remove(file_name)
        self._remove_entry(file_name)

    # ------------------------------------------------------------------ session
    def login(self, username, password):
        session_id = self.proxy.login(username, password)
        self.session_id = session_id
        self.username = username
        return session_id

    def logout(self):
        if self.session_id:
            self.proxy.logout(self.session_id)
        self.clear_cache()
        self.session_id = None
        self.username = None

    # ------------------------------------------------------------------ file operations
    def read_file(self, file_name):
        cached = self._read_cache(file_name)
        if cached is not None:
            self.cache_hits += 1
            log_operation(self._user(), "CACHE_HIT", file_name, "SUCCESS", details=self.cache_dir)
            return cached
        self.cache_misses += 1
        log_operation(self._user(), "CACHE_MISS", file_name, "SUCCESS", details=self.cache_dir)
        content = self.proxy.read_file(self.session_id, file_name)
        self._store(file_name, content)
        return content

    def write_file(self, file_name, content):
        self.proxy.write_file(self.session_id, file_name, content)
        self._store(file_name, content)

    def create_file(self, file_name, permission):
        self.proxy.create_file(self.session_id, file_name, permission)
        self._evict(file_name)

    def delete_file(self, file_name):
        self.proxy.delete_file(self.session_id, file_name)
        self._evict(file_name)

    def list_files(self, owner=None):
        return self.proxy.list_files(self.session_id, owner)

    def search(self, keyword):
        kw = str(keyword).lower()
        cached = [name for name in self.cache_queue if kw in name.lower()]
        servers = self.proxy.search_files(self.session_id, keyword)
        return {"cache": cached, "servers": servers}

    def clear_cache(self):
        for name in list(self.cache_queue):
            self._remove_entry(name)
        self.cache_queue.clear()
        if os.path.isdir(self.cache_dir):
            try:
                for entry in os.listdir(self.cache_dir):
                    path = os.path.join(self.cache_dir, entry)
                    if os.path.isfile(path):
                        try:
                            os.remove(path)
                        except OSError:
                            pass
            except OSError:
                pass
        log_operation(self._user(), "CACHE_CLEAR", "-", "SUCCESS", details=self.cache_dir)
