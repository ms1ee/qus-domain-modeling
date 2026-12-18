"""Command-line entry point. Run as: python src/distributed_fs/main.py"""
import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.layout import cleanup_system, init_system  # noqa: E402
from distributed_fs.permissions import normalize_level  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>          Log in (default users: user1/password123, user2/password234, user3/password345)
  logout                               Log out and clean up local resources
  create <filename> <permission>       Permission: writable | readonly | private (default private)
  read <filename>                      Read a file (cache first)
  write <filename> "<content>"         Write a file
  delete <filename>                    Delete a file (owner, or permission 'full')
  search <keyword>                     Search local cache and storage servers
  ls [username]                        List files of a user and their distribution
  clear-cache                          Clear the local cache
  integrity                            Check replica existence and content of all files
  status                               Show storage server status, active sessions and distribution
  config                               Show system configuration
  init                                 Initialize system directories
  cleanup                              Delete all user data (configuration is kept)
  help                                 Show this help
  exit                                 Exit the system"""


def parse_content(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        raw = raw[1:-1]
    return raw.replace('\\"', '"').replace("\\n", "\n")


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

    def _session_id(self):
        if not self.client.session_id:
            raise FSError("Please login first.")
        return self.client.session_id

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        parts = line.strip().split(None, 1)
        if not parts:
            return True
        cmd = parts[0].lower()
        rest = parts[1].strip() if len(parts) > 1 else ""
        if cmd == "exit":
            self.client.close()
            print("Goodbye.")
            return False
        handler = self.commands.get(cmd)
        if handler is None:
            print(f"Unknown command: {cmd}. Type 'help' for usage.")
            return True
        try:
            handler(rest)
        except FSError as exc:
            print(exc)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        if interactive:
            print("Simplified Distributed File System. Type 'help' for commands.")
        while True:
            if interactive:
                sys.stdout.write("fs> ")
                sys.stdout.flush()
            line = stream.readline()
            if not line:
                break
            if not self.execute(line):
                break
        self.client.close()

    # ----- command handlers -----
    def cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        print(self.client.login(args[0], args[1]))

    def cmd_logout(self, rest):
        print(self.client.logout())

    def cmd_create(self, rest):
        args = rest.split()
        if not 1 <= len(args) <= 2:
            print("Usage: create <filename> <permission>")
            return
        permission = args[1] if len(args) == 2 else "private"
        normalize_level(permission)
        print(self.client.create_file(args[0], permission))

    def cmd_read(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, rest):
        parts = rest.split(None, 1)
        if len(parts) < 2:
            print('Usage: write <filename> "<content>"')
            return
        print(self.client.write_file(parts[0], parse_content(parts[1])))

    def cmd_delete(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        print(self.client.delete_file(args[0]))

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword or len(keyword.split()) != 1:
            print("Usage: search <keyword>")
            return
        session_id = self._session_id()
        cached = self.client.cached_matches(keyword)
        results = self.proxy.search(session_id, keyword)
        print(f"Search results for '{keyword}':")
        if not cached and not results:
            print("  No matching files found.")
            return
        for name in cached:
            print(f"  [cache] {name}")
        for item in results:
            locations = ", ".join(item["locations"]) if item["locations"] else "none"
            print(f"  [storage] {item['name']} (owner={item['owner']}) locations: {locations}")

    def cmd_ls(self, rest):
        args = rest.split()
        session_id = self._session_id()
        owner = args[0] if args else None
        rows = self.proxy.list_files(session_id, owner)
        print(f"Files of {owner or self.client.username}:")
        if not rows:
            print("  No files found.")
            return
        for row in rows:
            distribution = ", ".join(f"{s}={st}" for s, st in row["distribution"].items())
            print(
                f"  {row['name']} | owner={row['owner']} | permission={row['permission']} "
                f"| size={row['size']} | {distribution}"
            )

    def cmd_clear_cache(self, rest):
        print(self.client.clear_cache())

    def cmd_integrity(self, rest):
        session_id = self._session_id()
        rows = self.proxy.integrity(session_id)
        if not rows:
            print("No files to check.")
            return
        consistent = 0
        for row in rows:
            states = ", ".join(f"{s}={st}" for s, st in row["states"].items())
            if row["status"] == "CONSISTENT":
                consistent += 1
            print(f"  {row['name']} (owner={row['owner']}): {row['status']} [{states}]")
        print(f"Integrity check finished: {len(rows)} file(s), {consistent} consistent.")

    def cmd_status(self, rest):
        status = self.proxy.status()
        print("System status")
        print("Storage servers:")
        for server, state in status["servers"].items():
            print(f"  {server}: {state}")
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("File distribution:")
        for server, count in status["distribution"].items():
            print(f"  {server}: {count} file(s)")
        print(f"Total files: {status['total_files']}")

    def cmd_config(self, rest):
        config = self.proxy.config()
        print("System configuration")
        print(f"  Storage servers: {config['storage_server_count']}")
        print(f"  Maximum clients: {config['max_clients']}")
        print(f"  Cache capacity: {config['cache_size']} files")
        print(f"  Operation timeout: {config['operation_timeout']} seconds")

    def cmd_init(self, rest):
        print(init_system())

    def cmd_cleanup(self, rest):
        print(cleanup_system())
        self.client.clear_cache()

    def cmd_help(self, rest):
        print(HELP_TEXT)


def main():
    shell = Shell()
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        shell.client.close()
        print()


if __name__ == "__main__":
    main()
