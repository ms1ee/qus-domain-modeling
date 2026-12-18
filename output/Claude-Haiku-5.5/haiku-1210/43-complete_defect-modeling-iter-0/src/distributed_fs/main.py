"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""

import os
import re
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.config import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>         log in (default users: user1/password123, user2/password234, user3/password345)
  logout                              log out and clear local cache
  create <filename> <permission>      permission: full | writable | readonly | private
  read <filename>                     read a file (local cache first)
  write <filename> "<content>"        write a file (use \\n for a new line)
  delete <filename>                   delete a file
  search <keyword>                    search cache and storage servers
  ls [username]                       list files and their distribution
  clear-cache                         clear the local cache
  integrity                           check and repair replica consistency
  status                              show clients, storage servers and file distribution
  config                              show system configuration
  init                                initialize system directories
  cleanup                             delete all user data (keeps config/)
  help                                show this help
  exit                                exit the system"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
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
            "help": self.cmd_help,
        }

    # ------------------------------------------------------------------
    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first: login <username> <password>")

    @staticmethod
    def _usage(text):
        raise FSError(f"Usage: {text}")

    # ------------------------------------------------------------------
    def cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            self._usage("login <username> <password>")
        print(self.client.login(args[0], args[1]))

    def cmd_logout(self, rest):
        self._require_login()
        print(self.client.logout())

    def cmd_create(self, rest):
        args = rest.split()
        if len(args) != 2:
            self._usage("create <filename> <permission>")
        self._require_login()
        print(self.client.create_file(args[0], args[1]))

    def cmd_read(self, rest):
        args = rest.split()
        if len(args) != 1:
            self._usage("read <filename>")
        self._require_login()
        print(self.client.read_file(args[0]))

    def cmd_write(self, rest):
        match = re.match(r"^(\S+)\s*(.*)$", rest, re.DOTALL)
        if not match or match.group(2) == "":
            self._usage('write <filename> "<content>"')
        name = match.group(1)
        raw = match.group(2).strip()
        if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
            raw = raw[1:-1]
        content = raw.replace("\\n", "\n")
        self._require_login()
        print(self.client.write_file(name, content))

    def cmd_delete(self, rest):
        args = rest.split()
        if len(args) != 1:
            self._usage("delete <filename>")
        self._require_login()
        print(self.client.delete_file(args[0]))

    def cmd_search(self, rest):
        args = rest.split()
        if len(args) != 1:
            self._usage("search <keyword>")
        self._require_login()
        cache_hits, results = self.client.search(args[0])
        for name in cache_hits:
            print(f"[cache] {name}")
        for row in results:
            locations = ",".join(row["locations"]) or "-"
            print(f"[storage] {row['name']}  owner={row['owner']}  "
                  f"permission={row['permission']}  locations={locations}")
        if not cache_hits and not results:
            print("No matching files found.")

    def cmd_ls(self, rest):
        args = rest.split()
        if len(args) > 1:
            self._usage("ls [username]")
        self._require_login()
        rows = self.client.list_files(args[0] if args else None)
        if not rows:
            print("No files found.")
            return
        for row in rows:
            replicas = ", ".join(f"{s}={st}" for s, st in row["replicas"].items())
            print(f"{row['name']}  owner={row['owner']}  permission={row['permission']}  "
                  f"size={row['size']}B  replicas: {replicas}")

    def cmd_clear_cache(self, rest):
        print(self.client.clear_cache())

    def cmd_integrity(self, rest):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for row in results:
            replicas = ", ".join(f"{s}={st}" for s, st in row["replicas"].items()) or "no replicas"
            print(f"{row['file_id']}: {replicas} -> {row['outcome']}")

    def cmd_status(self, rest):
        info = self.proxy.status()
        print("Active clients:")
        if not info["clients"]:
            print("  none")
        for c in info["clients"]:
            print(f"  {c['client_id']} user={c['username']} login_time={c['login_time']}")
        print(f"Clients: {len(info['clients'])}/{info['max_clients']}")
        print("Storage servers:")
        for name, server in info["servers"].items():
            print(f"  {name}: {server['health']}, replicas={server['replicas']}")
        print(f"Total files: {info['total_files']}")
        print("File distribution:")
        if not info["distribution"]:
            print("  none")
        for fid, holders in info["distribution"].items():
            print(f"  {fid}: {', '.join(holders) if holders else 'no replicas available'}")

    def cmd_config(self, rest):
        cfg = self.proxy.show_config()
        print(f"Storage server count: {cfg['storage_server_count']}")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")
        print(f"Maximum file size: {cfg['max_file_size']} bytes")

    def cmd_init(self, rest):
        print(self.proxy.init())

    def cmd_cleanup(self, rest):
        print(self.proxy.cleanup())
        if self.client.cache_queue or os.path.isdir(self.client.cache_dir):
            self.client.clear_cache()

    def cmd_help(self, rest):
        print(HELP_TEXT)

    # ------------------------------------------------------------------
    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        line = line.strip()
        if not line or line.startswith("#"):
            return True
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        if cmd == "exit":
            return False
        handler = self.commands.get(cmd)
        if handler is None:
            print(f"Unknown command: {cmd}. Type 'help' for usage.")
            return True
        try:
            handler(rest)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def run(self):
        interactive = sys.stdin.isatty()
        while True:
            if interactive:
                sys.stdout.write("fs> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if line == "":
                break
            if not self.execute(line):
                break
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass


def main():
    shell = Shell()
    shell.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
