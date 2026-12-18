"""Interactive command interpreter reading commands from stdin."""
import shlex
import sys

from distributed_fs import paths
from distributed_fs.client import Client
from distributed_fs.config import ensure_default_configs
from distributed_fs.errors import FSError, SessionError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        log in as a user
  logout                             log out the current user
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>                    read a file (local cache first)
  write <filename> "<content>"       write text content to a file
  delete <filename>                  delete a file you may delete
  search <keyword>                   search local cache and storage servers
  ls [username]                      list files of a user with replica status
  clear-cache                        clear the local cache
  integrity                          check and repair replica consistency
  status                             show clients, storage servers and distribution
  config                             show system configuration
  init                               create directory layout and default configs
  cleanup                            delete all user data (keeps config/)
  help                               show this help
  exit                               exit the program"""


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy or Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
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
            "help": self._cmd_help,
            "exit": self._cmd_exit,
            "quit": self._cmd_exit,
        }

    # ------------------------------------------------------------ main loop
    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        print("Simplified Distributed File System. Type 'help' for commands.")
        try:
            while True:
                if interactive:
                    prompt_user = self.client.username or "guest"
                    sys.stdout.write(f"{prompt_user}> ")
                    sys.stdout.flush()
                line = stream.readline()
                if line == "":
                    break
                if self.execute(line.strip()) is False:
                    break
        except KeyboardInterrupt:
            print()
        finally:
            self.shutdown()

    def shutdown(self):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FSError:
                pass

    def execute(self, line):
        """Execute one command line. Returns False when the program should exit."""
        if not line:
            return True
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            return True
        command = tokens[0].lower()
        args = tokens[1:]
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for commands.")
            return True
        try:
            result = handler(args)
        except FSError as exc:
            print(exc.message)
            return True
        except OSError as exc:
            print(f"System error: {exc}")
            return True
        return result is not False

    def _require_login(self):
        if self.client.session_id is None:
            raise SessionError("Please login first.")

    # ------------------------------------------------------------ handlers
    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            self.client.logout()
        try:
            self.client.login(args[0], args[1])
        except FSError as exc:
            print(exc.message)
            return
        print(f"Login successful. Welcome, {args[0]}.")

    def _cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def _cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.proxy.create_file(self.client.session_id, args[0], args[1].lower())
        print("File created successfully.")

    def _cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(content)

    def _cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.proxy.delete_file(self.client.session_id, args[0])
        self.client.forget(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        keyword = args[0]
        local = [name for name in self.client.cache_queue if keyword.lower() in name.lower()]
        print("Local cache:")
        if local:
            for name in local:
                print(f"  {name}")
        else:
            print("  (no matches)")
        results = self.proxy.search_files(self.client.session_id, keyword)
        print("Storage servers:")
        if not results:
            print("  (no matches)")
        for entry in results:
            print(f"  {entry['name']} owner={entry['owner']} "
                  f"locations={','.join(entry['locations'])}")

    def _cmd_ls(self, args):
        self._require_login()
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        rows = self.proxy.list_files(self.client.session_id, args[0] if args else None)
        if not rows:
            print("No files found.")
            return
        print(f"{'NAME':<20} {'OWNER':<10} {'PERMISSION':<11} {'SIZE':>8}  "
              f"{'MODIFIED':<19}  REPLICAS")
        for row in rows:
            replicas = ", ".join(f"{s}={st}" for s, st in row["replicas"].items())
            print(f"{row['name']:<20} {row['owner']:<10} {row['permission']:<11} "
                  f"{row['size']:>8}  {row['modified']:<19}  {replicas}")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        for entry in report:
            replicas = ", ".join(f"{s}={st}" for s, st in entry["replicas"].items())
            print(f"{entry['file_id']}: {entry['status']} ({replicas})")
        print(f"Checked {len(report)} file(s).")

    def _cmd_status(self, args):
        info = self.proxy.status()
        print("Active clients:")
        if not info["clients"]:
            print("  (none)")
        for client in info["clients"]:
            print(f"  {client['client_id']} user={client['username']} pid={client['pid']}")
        print("Storage servers:")
        for server, state in info["servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        for server, count in info["distribution"].items():
            print(f"  {server}: {count} replica(s)")
        print(f"Total files: {info['file_count']}")
        print(f"Local cache: {len(self.client.cache_queue)}/{self.client.cache_size} files "
              f"(hits={self.client.hits}, misses={self.client.misses})")

    def _cmd_config(self, args):
        cfg = self.proxy.config_info()
        print(f"Storage server count: {cfg['storage_servers']}")
        print(f"Maximum client count: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout: {cfg['operation_timeout']:g} seconds")
        print(f"Maximum file size: {cfg['max_file_size']} bytes")

    def _cmd_init(self, args):
        paths.ensure_layout()
        ensure_default_configs()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up.")

    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_exit(self, args):
        print("Goodbye.")
        return False


def run():
    Shell().run(sys.stdin)
