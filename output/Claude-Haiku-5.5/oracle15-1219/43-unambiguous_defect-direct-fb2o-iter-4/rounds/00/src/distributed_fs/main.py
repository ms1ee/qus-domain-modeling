"""Command-line entry point.

Run from the task root with:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""
import os
import re
import shlex
import sys
import time

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

WRITE_PATTERN = re.compile(r'^write\s+(\S+)\s+"(.*)"\s*$', re.DOTALL)

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out and clear local cache
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file (local cache first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files of a user and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica existence and content integrity
  status                             Show active clients, servers and file distribution
  config                             Show core system configuration
  init                               Initialize the directory structure
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Exit the system"""


def format_states(states):
    return ", ".join(f"{server}={state}" for server, state in states.items())


class Shell:
    """Parses and executes user commands."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.commands = {
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "create": self.cmd_create,
            "read": self.cmd_read,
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

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        line = line.strip()
        if not line:
            return True
        first = line.split(None, 1)[0].lower()
        if first == "exit":
            print("Goodbye.")
            return False
        if first == "write":
            match = WRITE_PATTERN.match(line)
            if not match:
                print('Usage: write <filename> "<content>"')
                return True
            self._safe(self.cmd_write, [match.group(1), match.group(2)])
            return True
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        handler = self.commands.get(tokens[0].lower())
        if handler is None:
            print(f"Unknown command: {tokens[0]}. Type 'help' for available commands.")
            return True
        self._safe(handler, tokens[1:])
        return True

    @staticmethod
    def _safe(handler, args):
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")

    # ------------------------------------------------------------ handlers
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}!")

    def cmd_logout(self, args):
        self.client.logout()
        print("Logged out successfully.")

    def cmd_create(self, args):
        if len(args) not in (1, 2):
            print("Usage: create <filename> <permission>")
            return
        permission = args[1] if len(args) == 2 else "private"
        self.client.create_file(args[0], permission)
        print("File created successfully.")

    def cmd_write(self, args):
        self.client.write_file(args[0], args[1])
        print("File written successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- {args[0]} (source: {self.client.last_source}) ---")
        print(content, end="" if content.endswith("\n") else "\n")
        print(f"--- end of {args[0]} ---")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        cache_hits, results = self.client.search(args[0])
        print("Local cache matches:")
        if not cache_hits:
            print("  (none)")
        for name in cache_hits:
            print(f"  {name}")
        print("Storage matches:")
        if not results:
            print("  (none)")
        for row in results:
            print(f"  {row['name']} owner={row['owner']} replicas: {format_states(row['replicas'])}")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        owner = args[0] if args else None
        rows = self.client.list_files(owner)
        shown = owner or self.client.username
        print(f"Files of {shown}:")
        if not rows:
            print("  (no files)")
        for row in rows:
            print(f"  {row['name']:<20} {row['permission']:<9} {row['size']:>8} bytes  "
                  f"{format_states(row['replicas'])}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        rows = self.client.integrity()
        if not rows:
            print("No files to check.")
            return
        print("Integrity check results:")
        for row in rows:
            recovered = ", ".join(row["recovered"]) or "none"
            print(f"  {row['file_id']}: {row['status']} | replicas: "
                  f"{format_states(row['replicas'])} | recovered: {recovered}")
        print(f"Checked {len(rows)} file(s).")

    def cmd_status(self, args):
        st = self.proxy.system_status()
        print("Active clients:")
        active = st["active_clients"]
        if not active:
            print("  (none)")
        else:
            print(f"  {'CLIENT':<18} {'USER':<10} {'LOGIN TIME':<10} SESSION")
            for record in active:
                login = time.strftime("%H:%M:%S", time.localtime(record.get("login_time", 0)))
                print(f"  {record.get('client_id', '-'):<18} {record.get('username', '-'):<10} "
                      f"{login:<10} {record.get('session_id', '-')}")
        print(f"  ({len(active)}/{st['max_clients']} client slots in use)")
        print("Storage servers:")
        for server, info in st["servers"].items():
            print(f"  {server:<10} {info['status']:<8} files={info['files']}")
        print("File distribution:")
        if not st["distribution"]:
            print("  (no files)")
        for row in st["distribution"]:
            print(f"  {row['file_id']} (owner={row['owner']}): {format_states(row['replicas'])}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg.get("storage_servers", [])
        print("System configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Maximum clients: {cfg.get('max_clients')}")
        print(f"  Cache capacity limit: {cfg.get('cache_size')} files")
        print(f"  Operation timeout: {cfg.get('operation_timeout')} seconds")
        print(f"  Maximum file size: {cfg.get('max_file_size')} bytes")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        print("System cleanup completed. User data removed; configuration preserved.")

    def cmd_help(self, args):
        print(HELP_TEXT)

    def shutdown(self):
        self.client.close()


def main():
    shell = Shell()
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if not line:
                break
            if not shell.execute(line):
                break
    finally:
        shell.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
