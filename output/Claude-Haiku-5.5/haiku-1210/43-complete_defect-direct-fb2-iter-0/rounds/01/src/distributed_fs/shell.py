"""Command-line interface reading commands from stdin."""
import shlex
import sys
import time

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>          Log in as a user
  logout                               Log out
  create <filename> <permission>       Create a file (full|writable|readonly|private)
  read <filename>                      Read a file
  write <filename> "<content>"         Write text content to a file
  delete <filename>                    Delete a file
  search <keyword>                     Search cache and storage servers
  ls [username]                        List files of a user and their distribution
  clear-cache                          Clear the local cache
  integrity                            Check integrity of all replicas
  status                               Show clients, storage servers and distribution
  config                               Show system configuration
  init                                 Create the directory structure
  cleanup                              Delete all user data (keeps config/)
  help                                 Show this help
  exit                                 Exit the system"""


class Shell:
    PROMPT = "dfs> "

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self.commands = {
            "help": self._cmd_help,
            "login": self._cmd_login,
            "logout": self._cmd_logout,
            "create": self._cmd_create,
            "read": self._cmd_read,
            "write": self._cmd_write,
            "delete": self._cmd_delete,
            "search": self._cmd_search,
            "ls": self._cmd_ls,
            "clear-cache": self._cmd_clear_cache,
            "integrity": self._cmd_integrity,
            "status": self._cmd_status,
            "config": self._cmd_config,
            "init": self._cmd_init,
            "cleanup": self._cmd_cleanup,
            "exit": self._cmd_exit,
            "quit": self._cmd_exit,
        }

    def run(self):
        interactive = sys.stdin.isatty()
        print("Simplified Distributed File System. Type 'help' for commands.")
        try:
            while self.running:
                if interactive:
                    sys.stdout.write(self.PROMPT)
                    sys.stdout.flush()
                line = sys.stdin.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                self.execute(line)
        finally:
            self.client.close()
        return 0

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: unbalanced quotes in command.")
            return
        if not tokens:
            return
        cmd = tokens[0].lower()
        args = tokens[1:]
        handler = self.commands.get(cmd)
        if handler is None:
            print(f"Unknown command: {cmd}. Type 'help' for commands.")
            return
        try:
            handler(args)
        except DFSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")

    def _need_login(self):
        if not self.client.session_id:
            raise DFSError("Please login first.")

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {self.client.username}! (client {self.client.client_id})")

    def _cmd_logout(self, args):
        self._need_login()
        print(self.client.logout())

    def _cmd_create(self, args):
        self._need_login()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        print(self.client.create_file(args[0], args[1]))

    def _cmd_read(self, args):
        self._need_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        print(self.client.read_file(args[0]))

    def _cmd_write(self, args):
        self._need_login()
        if not args:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def _cmd_delete(self, args):
        self._need_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        print(self.client.delete_file(args[0]))

    def _cmd_search(self, args):
        self._need_login()
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        result = self.client.search(args[0])
        found = False
        for row in result["storage"]:
            found = True
            locations = ",".join(row["locations"]) or "-"
            print(f"{row['identifier']}  owner={row['owner']}  "
                  f"permission={row['permission']}  locations={locations}")
        for name in result["cache"]:
            found = True
            print(f"{name}  location=cache")
        if not found:
            print("No matching files found.")

    def _cmd_ls(self, args):
        self._need_login()
        owner = args[0] if args else None
        rows = self.client.list_files(owner)
        if not rows:
            print("No files found.")
            return
        print(f"{'OWNER':<10} {'FILE':<24} {'PERMISSION':<11} {'SIZE':>8}  "
              f"{'MODIFIED':<16}  DISTRIBUTION")
        for row in rows:
            dist = " ".join(f"{s}:{st}" for s, st in row["distribution"].items())
            modified = (time.strftime("%Y-%m-%d %H:%M", time.localtime(row["modified"]))
                        if row["modified"] else "-")
            print(f"{row['owner']:<10} {row['name']:<24} {row['permission']:<11} "
                  f"{row['size']:>8}  {modified:<16}  {dist}")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        rows = self.proxy.integrity_check()
        if not rows:
            print("No files to check.")
            return
        for row in rows:
            replicas = " ".join(f"{s}={st}" for s, st in row["replicas"].items())
            print(f"{row['identifier']}: {row['status']} ({replicas})")
        issues = sum(1 for r in rows if r["status"] not in ("CONSISTENT", "RECOVERED"))
        print(f"Checked {len(rows)} file(s), {issues} issue(s) found.")

    def _cmd_status(self, args):
        st = self.proxy.system_status()
        print(f"Active clients: {len(st['clients'])} (max {st['max_clients']})")
        for c in st["clients"]:
            print(f"  client {c['client_id']}: {c['username']} (pid {c['pid']})")
        print("Storage servers:")
        for server, info in st["servers"].items():
            print(f"  {server}: {info['status']}, {info['files']} file(s)")
        print(f"File distribution: {st['total_files']} file(s) in total")
        for owner, count in sorted(st["owners"].items()):
            print(f"  {owner}: {count} file(s)")

    def _cmd_config(self, args):
        cfg = self.proxy.get_config()
        servers = cfg["storage_servers"]
        print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} file(s)")
        print(f"Operation timeout: {cfg['operation_timeout']} second(s)")
        print(f"Max file size: {cfg['max_file_size']} bytes")

    def _cmd_init(self, args):
        print(self.proxy.init_system())

    def _cmd_cleanup(self, args):
        print(self.proxy.cleanup_system())
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_exit(self, args):
        self.client.close()
        self.running = False
        print("Goodbye.")


def run():
    return Shell().run()
