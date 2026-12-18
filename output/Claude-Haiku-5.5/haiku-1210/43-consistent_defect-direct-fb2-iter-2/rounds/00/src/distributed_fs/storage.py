"""Storage servers: replicated file placement, health, recovery and integrity."""
import os
from collections import Counter

from .common import FSError, checksum, read_text, remove_path, write_text_atomic
from .paths import server_root


class Storage:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    # ----- health and paths -------------------------------------------------
    def is_online(self, server):
        root = server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def online_servers(self):
        return [s for s in self.server_names if self.is_online(s)]

    def replica_path(self, server, owner, name):
        return os.path.join(server_root(server), owner, f"{owner}_{name}")

    def file_exists(self, owner, name):
        return any(
            os.path.isfile(self.replica_path(s, owner, name)) for s in self.online_servers()
        )

    def find_owner(self, name, candidates):
        for owner in candidates:
            if self.file_exists(owner, name):
                return owner
        return None

    def owner_dirs(self):
        owners = set()
        for server in self.server_names:
            root = server_root(server)
            if not os.path.isdir(root):
                continue
            for entry in os.listdir(root):
                if not entry.startswith(".") and os.path.isdir(os.path.join(root, entry)):
                    owners.add(entry)
        return owners

    # ----- data operations --------------------------------------------------
    def read_content(self, owner, name):
        """Return (content, repaired_servers). Repairs missing/corrupt replicas."""
        if not self.online_servers():
            raise FSError("No storage server is available.")
        present = {}
        for server in self.server_names:
            if not self.is_online(server):
                continue
            path = self.replica_path(server, owner, name)
            if os.path.isfile(path):
                try:
                    present[server] = read_text(path)
                except OSError:
                    continue
        if not present:
            raise FSError("File not found.")
        good = Counter(present.values()).most_common(1)[0][0]
        repaired = []
        for server in self.server_names:
            if present.get(server) != good:
                write_text_atomic(self.replica_path(server, owner, name), good)
                repaired.append(server)
        return good, repaired

    def write_content(self, owner, name, content):
        """Synchronously write the content to every storage server."""
        for server in self.server_names:
            write_text_atomic(self.replica_path(server, owner, name), content)

    def delete_replicas(self, owner, name):
        removed = 0
        for server in self.server_names:
            path = self.replica_path(server, owner, name)
            if os.path.isfile(path):
                remove_path(path)
                removed += 1
        return removed

    def list_files_all(self):
        """Return {(owner, name): {"servers": [...], "size": int}}."""
        files = {}
        for server in self.server_names:
            root = server_root(server)
            if not os.path.isdir(root):
                continue
            for owner in sorted(os.listdir(root)):
                odir = os.path.join(root, owner)
                if owner.startswith(".") or not os.path.isdir(odir):
                    continue
                prefix = owner + "_"
                for fn in sorted(os.listdir(odir)):
                    fpath = os.path.join(odir, fn)
                    if (
                        fn.startswith(prefix)
                        and not fn.startswith(".")
                        and len(fn) > len(prefix)
                        and os.path.isfile(fpath)
                    ):
                        name = fn[len(prefix):]
                        info = files.setdefault((owner, name), {"servers": [], "size": 0})
                        info["servers"].append(server)
                        info["size"] = max(info["size"], os.path.getsize(fpath))
        return files

    def check_integrity(self, owner, name):
        states = {}
        contents = {}
        for server in self.server_names:
            if not self.is_online(server):
                states[server] = "unavailable"
                continue
            path = self.replica_path(server, owner, name)
            if not os.path.isfile(path):
                states[server] = "missing"
                continue
            try:
                contents[server] = read_text(path)
                states[server] = "ok"
            except OSError:
                states[server] = "unreadable"
        digest = None
        if contents:
            good = Counter(contents.values()).most_common(1)[0][0]
            for server, text in contents.items():
                if text != good:
                    states[server] = "corrupted"
            digest = checksum(good)
        consistent = bool(contents) and all(v == "ok" for v in states.values())
        return {
            "file": f"{owner}_{name}",
            "owner": owner,
            "name": name,
            "replicas": states,
            "consistent": consistent,
            "checksum": digest,
        }

    def server_status(self):
        files = self.list_files_all()
        status = {}
        for server in self.server_names:
            count = sum(1 for info in files.values() if server in info["servers"])
            status[server] = {
                "status": "online" if self.is_online(server) else "offline",
                "files": count,
            }
        return status

    def clear_servers(self):
        for server in self.server_names:
            root = server_root(server)
            if not os.path.isdir(root):
                continue
            for entry in os.listdir(root):
                remove_path(os.path.join(root, entry))
