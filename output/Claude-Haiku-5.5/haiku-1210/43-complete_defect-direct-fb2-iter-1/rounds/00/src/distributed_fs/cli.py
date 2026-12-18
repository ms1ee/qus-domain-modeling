"""Command line interface reading commands from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.paths import SERVER_NAMES
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>      permission: full, writable, readonly, private
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls [username]
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""


class Shell:
    """Dispatches command lines to proxy and client operations."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)

    # ---------------------------------------------------------- framework
    def _require_login(self):
        if self.client.session_id is None:
            raise FSError("Please login first.")

    def run(self, lines):
        try:
            for line in lines:
                if not self.execute(line):
                    break
        finally:
            self.shutdown()

    def shutdown(self):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FSError:
                pass

    def execute(self, line):
        """Execute one command line. Return False when the shell should stop."""
        line = line.strip()
        if not line or line.startswith("#"):
            return True
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: invalid command syntax.")
            return True
        command = tokens[0].lower()
        args = tokens[1:]
        if command == "exit":
            print("Goodbye.")
            return False
        handler = getattr(self, "cmd_" + command.replace("-", "_"), None)
        if handler is None:
            print(f"Unknown command: {tokens[0]}. Type 'help' for usage.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"Error: {exc}")
        return True

    # ----------------------------------------------------------- commands
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}.")

    def cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        self.proxy.create_file(self.client.session_id, args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        print(self.client.read_file(args[0]))

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        self.client.write_file(args[0], " ".join(args[1:]))
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.proxy.delete_file(self.client.session_id, args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        cached = self.client.search_cache(args[0])
        print("Local cache matches:")
        if not cached:
            print("  none")
        for name in cached:
            print(f"  {name}")
        results = self.proxy.search(self.client.session_id, args[0])
        print("Storage matches:")
        if not results:
            print("  none")
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['owner']}_{item['name']} owner={item['owner']} "
                  f"permission={item['permission']} locations={locations}")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        target = args[0] if args else None
        items = self.proxy.list_files(self.client.session_id, target)
        if not items:
            print("No files found.")
            return
        for item in items:
            replicas = " ".join(f"{s}:{item['replicas'][s]}" for s in SERVER_NAMES)
            print(f"{item['name']} owner={item['owner']} "
                  f"permission={item['permission']} {replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity(self.client.session_id)
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = " ".join(f"{s}:{item['replicas'][s]}" for s in SERVER_NAMES)
            print(f"{item['owner']}_{item['name']}: {item['status']} {replicas}")
        print("Integrity check completed.")

    def cmd_status(self, args):
        status = self.proxy.status()
        print("Active clients:")
        if not status["active_clients"]:
            print("  none")
        for client in status["active_clients"]:
            print(f"  {client['client_id']} user={client['username']} "
                  f"session={client['session_id']}")
        print("Storage servers:")
        for name, state in status["storage_servers"].items():
            print(f"  {name}: {state}")
        print("File distribution:")
        for name, count in status["file_distribution"].items():
            print(f"  {name}: {count} replica(s)")
        print("Files:")
        if not status["files"]:
            print("  none")
        for identifier, locations in status["files"].items():
            print(f"  {identifier}: {', '.join(locations) or 'none'}")
        print(f"Total files: {status['total_files']}")
        print(f"Local cache: hits={self.client.cache_hits} "
              f"misses={self.client.cache_misses} cached={len(self.client.cache_queue)}")

    def cmd_config(self, args):
        cfg = self.proxy.config()
        print(f"Storage servers: {len(SERVER_NAMES)} ({', '.join(SERVER_NAMES)})")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity: {cfg['cache_size']} files")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")
        print(f"Max file size: {cfg['max_file_size']} bytes")

    def cmd_init(self, args):
        print(self.proxy.init())

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup())


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0
