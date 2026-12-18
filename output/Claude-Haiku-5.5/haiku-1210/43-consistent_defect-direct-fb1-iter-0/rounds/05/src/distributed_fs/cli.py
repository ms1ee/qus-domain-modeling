"""Interactive command shell reading commands line by line from stdin."""

import os
import shlex
import shutil
import sys

from distributed_fs.client import Client
from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    ensure_default_configs,
    ensure_directories,
    load_system_config,
)
from distributed_fs.errors import DFSError
from distributed_fs.proxy import Proxy


def _clear_directory(path):
    """Remove the contents of a directory but keep the directory itself."""
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        full = os.path.join(path, name)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full, ignore_errors=True)
        else:
            try:
                os.remove(full)
            except OSError:
                pass


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.interactive = sys.stdin.isatty()
        self.commands = {
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "create": self.cmd_create,
            "read": self.cmd_read,
            "write": self.cmd_write,
            "delete": self.cmd_delete,
            "search": self.cmd_search,
            "ls": self.cmd_ls,
            "clear-cache": self.cmd_clear_cache,
            "integrity": self.cmd_integrity,
            "status": self.cmd_status,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
        }

    @property
    def logged_in(self):
        return self.client.session_id is not None

    def _require_login(self):
        if not self.logged_in:
            print("Please login first.")
            return False
        return True

    def run(self):
        while True:
            if self.interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if not line:
                break
            if self.dispatch(line.strip()):
                break
        if self.logged_in:
            self._safe_logout()

    def dispatch(self, line):
        """Execute one command line. Returns True when the shell should exit."""
        if not line:
            return False
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: invalid command syntax (check quotes).")
            return False
        if not tokens:
            return False
        command, args = tokens[0].lower(), tokens[1:]
        if command == "exit":
            self.cmd_exit(args)
            return True
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}")
            return False
        try:
            handler(args)
        except DFSError as exc:
            print(str(exc))
        except Exception as exc:  # last-resort guard so the shell keeps running
            print(f"Error: {exc}")
        sys.stdout.flush()
        return False

    def _safe_logout(self):
        try:
            self.client.logout()
        except Exception as exc:
            print(f"Error during logout: {exc}")

    # ---------------------------------------------------------------- session

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.logged_in:
            print(f"Already logged in as {self.client.username}. Logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.client.attach(session_id, username)
        print("Login successful.")

    def cmd_logout(self, args):
        if not self._require_login():
            return
        self.client.logout()
        print("Logged out.")

    def cmd_exit(self, args):
        if self.logged_in:
            self._safe_logout()
        print("Goodbye.")

    # ------------------------------------------------------------- file ops

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        if not self._require_login():
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        if not self._require_login():
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        if not self._require_login():
            return
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        if not self._require_login():
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if not args:
            print("Usage: search <keyword>")
            return
        if not self._require_login():
            return
        results = self.client.search(" ".join(args))
        if not results:
            print("No matching files found.")
            return
        for entry in results:
            locations = ", ".join(entry.get("locations", [])) or "-"
            print(f"{entry['file_name']}  owner={entry.get('owner', '-')}  locations={locations}")

    def cmd_ls(self, args):
        if not self._require_login():
            return
        files = self.client.list_files()
        if not files:
            print("No files found.")
            return
        for entry in files:
            distribution = " ".join(f"{s}:{st}" for s, st in entry["distribution"].items())
            print(f"{entry['file_name']}  permission={entry['permission']}  "
                  f"size={entry['size']}  [{distribution}]")

    def cmd_clear_cache(self, args):
        # The cache is local to this client process and needs no session.
        self.client.clear_cache()
        print("Cache cleared.")

    # ------------------------------------------------------- system commands

    def cmd_integrity(self, args):
        if not self._require_login():
            return
        report = self.proxy.integrity_check(self.client.session_id)
        if not report:
            print("No files to check.")
            return
        for item in report:
            replicas = ", ".join(f"{s}={st}" for s, st in item["replicas"].items())
            print(f"{item['identifier']}: {item['status']} [{replicas}]")
            if item["repaired"]:
                print(f"  repaired replicas: {', '.join(item['repaired'])}")
        print("Integrity check complete.")

    def cmd_status(self, args):
        st = self.proxy.status()
        print(f"Active Sessions: {st['active_sessions']} / {st['max_clients']}")
        for server, info in st["servers"].items():
            state = "online" if info["healthy"] else "offline"
            print(f"Storage {server}: {state}, files stored: {info['files']}")
        print(f"Total files: {st['total_files']}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg["storage_servers"]
        print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        ensure_directories(load_system_config()["storage_servers"])
        ensure_default_configs()
        print("System initialized.")

    def cmd_cleanup(self, args):
        if self.logged_in:
            self._safe_logout()
        for path in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(path)
        ensure_directories(self.proxy.servers)
        print("System cleaned up. Configuration preserved.")


def main():
    shell = Shell()
    shell.run()
    return 0
