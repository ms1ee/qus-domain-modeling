"""Command-line entry point. Run as: python src/distributed_fs/main.py"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.paths import PERMISSION_LEVELS  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in
  logout                             Log out
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity and repair damaged copies
  status                             Show active clients, storage servers and distribution
  config                             Show core configuration
  init                               Create the system directory structure
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Log out and exit"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
            "help": self.cmd_help,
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

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")

    def run(self, stream):
        print("Distributed file system ready. Type 'help' for commands.")
        for raw in stream:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.lower() in ("exit", "quit"):
                break
            try:
                parts = shlex.split(line)
            except ValueError as exc:
                print(f"Error: invalid command syntax: {exc}")
                continue
            name = parts[0].lower()
            args = parts[1:]
            handler = self.handlers.get(name)
            if handler is None:
                print(f"Unknown command: {name}. Type 'help' for commands.")
                continue
            try:
                handler(args)
            except FSError as exc:
                print(exc)
            except OSError as exc:
                print(f"Error: {exc}")
            sys.stdout.flush()
        self.shutdown()

    def shutdown(self):
        self.client.shutdown()
        sys.stdout.flush()

    # ----------------------------------------------------------- handlers
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        self.client.login(username, password)
        print(f"Login successful. Welcome, {username}!")

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out successfully.")

    def cmd_create(self, args):
        self._require_login()
        if len(args) not in (1, 2):
            print("Usage: create <filename> <permission>")
            return
        permission = args[1].lower() if len(args) == 2 else "private"
        if permission not in PERMISSION_LEVELS:
            print("Invalid permission. Use full, writable, readonly or private.")
            return
        self.client.create_file(args[0], permission)
        print("File created successfully.")

    def cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(content)

    def cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        result = self.client.search(args[0])
        print("Local cache matches:")
        if not result["cache"]:
            print("  (none)")
        for name in result["cache"]:
            print(f"  {name}")
        print("Storage server matches:")
        if not result["storage"]:
            print("  (none)")
        for item in result["storage"]:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['identifier']}  owner={item['owner']}  "
                  f"permission={item['permission']}  locations={locations}")

    def cmd_ls(self, args):
        self._require_login()
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        rows = self.client.list_files(args[0] if args else None)
        if not rows:
            print("No files found.")
            return
        print(f"{'NAME':<20}{'OWNER':<10}{'PERMISSION':<12}{'SIZE':>8}  DISTRIBUTION")
        for row in rows:
            distribution = ", ".join(f"{s}={st}" for s, st in row["replicas"].items())
            print(f"{row['name']:<20}{row['owner']:<10}{row['permission']:<12}"
                  f"{row['size']:>8}  {distribution}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check(self.client.session_id)
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = ", ".join(f"{s}={st}" for s, st in item["replicas"].items())
            print(f"{item['identifier']}: {replicas} -> {item['result']}")
        print(f"Checked {len(results)} file(s).")

    def cmd_status(self, args):
        status = self.proxy.status()
        print(f"Active clients ({len(status['clients'])}/{status['max_clients']}):")
        if not status["clients"]:
            print("  (none)")
        for client in status["clients"]:
            print(f"  {client['client_id']}  user={client['username']}  "
                  f"session={client['session_id'][:8]}  since={client['login_time']}")
        print("Storage servers:")
        for server, state in status["servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        for server, count in status["distribution"].items():
            print(f"  {server}: {count} replica(s)")
        print(f"Total files: {status['total_files']}")

    def cmd_config(self, args):
        config = self.proxy.config()
        print("System configuration:")
        print(f"  Storage servers: {len(config.get('storage_servers', []))}")
        print(f"  Maximum clients: {config.get('max_clients')}")
        print(f"  Cache capacity: {config.get('cache_size')} files")
        print(f"  Operation timeout: {config.get('operation_timeout')} seconds")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup_system())
        self.client.clear_cache()
        print("Configuration files were preserved.")


def main():
    shell = Shell()
    shell.run(sys.stdin)


if __name__ == "__main__":
    main()
