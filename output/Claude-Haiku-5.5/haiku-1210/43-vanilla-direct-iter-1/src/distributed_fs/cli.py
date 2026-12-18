"""Command line interface: reads commands from stdin and dispatches them."""
import shlex
import sys

from distributed_fs.bootstrap import ensure_base_dirs
from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check integrity and consistency of all replicas
  status                             Show system status
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete all user data (config/ is preserved)
  help                               Show this help
  exit                               Exit the system"""


def _fmt_list(items):
    return ", ".join(items) if items else "none"


class Shell:
    """Command interpreter bound to one client process."""

    def __init__(self):
        ensure_base_dirs()
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self._closed = False
        self._commands = {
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
            "exit": self.cmd_exit,
        }

    # ------------------------------------------------------------------ helpers
    def is_logged_in(self):
        return self.client.session_id is not None

    def _require_login(self):
        if not self.is_logged_in():
            raise FSError("Please login first.")

    def _end_session(self):
        if self.client.session_id is None:
            return
        self.proxy.logout(self.client.session_id)
        self.client.detach()

    # ------------------------------------------------------------------ dispatch
    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        result = None
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            return True
        if not tokens:
            return True
        handler = self._commands.get(tokens[0].lower())
        if handler is None:
            print(f"Unknown command: {tokens[0]}. Type 'help' for a list of commands.")
            return True
        try:
            result = handler(tokens[1:])
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")
        return result is not False

    def run(self, stream=None):
        stream = stream or sys.stdin
        try:
            while True:
                line = stream.readline()
                if line == "":
                    break
                if not line.strip():
                    continue
                if not self.execute(line):
                    break
        finally:
            self.shutdown()

    def shutdown(self):
        if self._closed:
            return
        self._closed = True
        try:
            self._end_session()
        except FSError:
            pass
        self.client.remove_cache_dir()

    # ------------------------------------------------------------------ commands
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.is_logged_in():
            self._end_session()
        session = self.proxy.login(args[0], args[1], self.client.client_id)
        self.client.attach(session["session_id"], session["username"])
        print("Login successful.")

    def cmd_logout(self, args):
        if not self.is_logged_in():
            print("Not logged in.")
            return
        self._end_session()
        print("Logged out.")

    def cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        name, level = args
        self.proxy.create_file(self.client.session_id, name, level)
        print("File created successfully.")

    def cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        sys.stdout.write(content)
        if not content.endswith("\n"):
            sys.stdout.write("\n")

    def cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        name = args[0]
        content = " ".join(args[1:])
        self.client.write_file(name, content)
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
        keyword = args[0]
        results = self.proxy.search_files(self.client.session_id, keyword)
        cached = self.client.search_cache(keyword)
        if not results and not cached:
            print("No matching files found.")
            return
        print(f"Search results for '{keyword}':")
        for item in results:
            print(f"  {item['identifier']} (owner: {item['owner']}) - locations: {_fmt_list(item['locations'])}")
        for name in cached:
            print(f"  {name} - locations: local cache")

    def cmd_ls(self, args):
        self._require_login()
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        owner = args[0] if args else self.client.username
        items = self.proxy.list_files(self.client.session_id, owner)
        print(f"Files of {owner}:")
        if not items:
            print("  (no files)")
            return
        for item in items:
            cached = "yes" if (item["owner"] == self.client.username
                               and item["name"] in self.client.cache_queue) else "no"
            print(f"  {item['name']:<24} permission={item['permission']:<9} "
                  f"size={item['size']} bytes  replicas: {_fmt_list(item['locations'])}  cached: {cached}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        consistent = 0
        for item in results:
            states = ", ".join(f"{server}: {state}" for server, state in item["replicas"].items())
            if not item["recoverable"]:
                label = "UNRECOVERABLE"
            elif item["consistent"]:
                label = "CONSISTENT"
                consistent += 1
            else:
                label = "RECOVERED"
            print(f"  {item['identifier']}: {label} ({states})")
        print(f"Integrity check complete: {consistent}/{len(results)} file(s) consistent before repair.")

    def cmd_status(self, args):
        status = self.proxy.status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        for session in status["sessions"]:
            print(f"  user={session['username']} client={session['client_id']}")
        print("Storage servers:")
        for server, state in status["servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for item in status["files"]:
            print(f"  {item['identifier']}: {_fmt_list(item['locations'])}")
        if self.is_logged_in():
            print(f"Local cache: {len(self.client.cache_queue)} / {self.client.cache_size} files, "
                  f"hit rate {self.client.hit_rate():.0%}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg.get("storage_servers", [])
        print(f"Storage servers: {len(servers)} ({_fmt_list(servers)})")
        print(f"Max clients: {cfg.get('max_clients')}")
        print(f"Cache capacity: {cfg.get('cache_size')} files per client")
        print(f"Operation timeout: {cfg.get('operation_timeout')} seconds")
        print(f"Max file size: {int(cfg.get('max_file_size', 512000)) // 1024}KB")

    def cmd_init(self, args):
        ensure_base_dirs()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up.")

    def cmd_exit(self, args):
        print("Exiting system.")
        return False


def main():
    Shell().run()
