"""Command-line interface: reads commands line by line from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search files in cache and storage servers
  ls [username]                      List files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all files
  status                             Show system status
  config                             Show system configuration
  init                               Initialize the system
  cleanup                            Delete all user data
  help                               Show this help
  exit                               Exit the system"""


class Shell:
    """Dispatches parsed commands to the client and proxy."""

    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.commands = {
            "help": self.cmd_help,
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "exit": self.cmd_exit,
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

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self, stream=None):
        stream = stream if stream is not None else sys.stdin
        interactive = False
        try:
            interactive = stream.isatty()
        except (AttributeError, ValueError):
            interactive = False
        try:
            while True:
                if interactive:
                    sys.stdout.write("dfs> ")
                    sys.stdout.flush()
                line = stream.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self.client.cleanup()
            sys.stdout.flush()

    def execute(self, line):
        """Run one command line. Returns False when the shell should stop."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        if not tokens:
            return True
        name, args = tokens[0].lower(), tokens[1:]
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command: {name}. Type 'help' for available commands.")
            return True
        try:
            result = handler(args)
        except DFSError as exc:
            print(str(exc))
            return True
        except OSError as exc:
            print(f"System error: {exc}")
            return True
        return result is not False

    def _require_login(self):
        if not self.client.logged_in:
            raise DFSError("Please login first.")

    @staticmethod
    def _usage(text):
        print(f"Usage: {text}")

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            self._usage("login <username> <password>")
            return
        if self.client.logged_in:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, args):
        if not self.client.logged_in:
            print("Please login first.")
            return
        self.client.logout()
        print("Logout successful.")

    def cmd_exit(self, args):
        self.client.cleanup()
        print("Goodbye.")
        return False

    def cmd_create(self, args):
        if len(args) != 2:
            self._usage("create <filename> <permission>")
            return
        self._require_login()
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            self._usage("read <filename>")
            return
        self._require_login()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        if content:
            sys.stdout.write(content)
            if not content.endswith("\n"):
                sys.stdout.write("\n")
            sys.stdout.flush()

    def cmd_write(self, args):
        if len(args) < 2:
            self._usage('write <filename> "<content>"')
            return
        self._require_login()
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            self._usage("delete <filename>")
            return
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            self._usage("search <keyword>")
            return
        self._require_login()
        results = self.client.search(args[0])
        if not results:
            print("No matching files found.")
            return
        for item in results:
            locations = list(item.get("locations", []))
            if item.get("cached"):
                locations.append("cache")
            owner = item.get("owner") or "-"
            permission = item.get("permission") or "-"
            print(f"{item['file_name']} | owner={owner} | permission={permission} | "
                  f"locations={', '.join(locations) or '-'}")

    def cmd_ls(self, args):
        if len(args) > 1:
            self._usage("ls [username]")
            return
        self._require_login()
        owner = args[0] if args else None
        files = self.client.list_files(owner)
        if not files:
            print("No files found.")
            return
        for item in files:
            replicas = ", ".join(f"{sid}={state}" for sid, state in item["replicas"].items())
            print(f"{item['file_name']} | owner={item['owner']} | permission={item['permission']} | "
                  f"size={item['size']} | replicas: {replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        self._require_login()
        results = self.client.integrity()
        if not results:
            print("No files to check.")
            return
        consistent = 0
        for item in results:
            if item["status"] == "CONSISTENT":
                consistent += 1
            replicas = ", ".join(f"{sid}={state}" for sid, state in item["replicas"].items())
            print(f"{item['file_id']}: {item['status']} | replicas: {replicas}")
        print(f"Integrity summary: {consistent} / {len(results)} files consistent.")

    def cmd_status(self, args):
        status = self.proxy.status()
        sessions = status["active_sessions"]
        print(f"Active Sessions: {len(sessions)} / {status['max_clients']}")
        for session in sessions:
            print(f"  {session['username']} (client {session['client_id']}, "
                  f"{session['login_status']})")
        print("Storage Servers:")
        for sid, state in status["servers"].items():
            print(f"  {sid}: {state}")
        print("File Distribution:")
        if not status["files"]:
            print("  (no files)")
        for item in status["files"]:
            replicas = ", ".join(f"{sid}={state}" for sid, state in item["replicas"].items())
            print(f"  {item['file_id']}: {replicas}")

    def cmd_config(self, args):
        cfg = self.proxy.config_summary()
        print(f"Storage servers: {cfg['storage_server_count']}")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_capacity']} files")
        print(f"Operation timeout threshold: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.initialize()
        self.client.ensure_cache_dir()
        print("System initialized.")

    def cmd_cleanup(self, args):
        if self.client.logged_in:
            self.client.logout()
        self.proxy.cleanup()
        self.client.ensure_cache_dir()
        print("System cleaned up.")


def main(argv=None):
    shell = Shell()
    shell.run(sys.stdin)
    return 0
