"""Command line interface: reads commands line by line from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.proxy import Proxy
from distributed_fs.utils import FSError

HELP_TEXT = """Commands:
  init                              Initialize the system directories
  login <username> <password>       Log in (one session per client process)
  logout                            Log out and clean up this client
  create <filename> <permission>    Create a file (full|writable|readonly|private)
  read <filename>                   Read a file
  write <filename> "<content>"      Write text content to a file
  delete <filename>                 Delete a file
  search <keyword>                  Search local cache and storage servers
  ls [username]                     List files of a user with replica status
  clear-cache                       Clear the local cache
  integrity                         Check integrity of all replicas
  status                            Show sessions, storage servers and distribution
  config                            Show system configuration
  cleanup                           Delete user data (keeps config/)
  help                              Show this help
  exit                              Exit the system (logs out automatically)"""


def _fmt_replicas(replicas):
    if not replicas:
        return "none"
    return ", ".join(f"{sid}={state}" for sid, state in sorted(replicas.items()))


class ShellApp:
    def __init__(self):
        self.proxy = Proxy()
        self.client = None
        self.session_id = None
        self.username = None
        self._handlers = {
            "help": self._cmd_help,
            "init": self._cmd_init,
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
            "cleanup": self._cmd_cleanup,
            "exit": self._cmd_exit,
            "quit": self._cmd_exit,
        }

    # ------------------------------------------------------------------ loop
    def run(self):
        interactive = sys.stdin.isatty()
        if interactive:
            print("Distributed File System ready. Type 'help' for commands.")
        try:
            while True:
                if interactive:
                    print("> ", end="", flush=True)
                line = sys.stdin.readline()
                if not line:
                    break
                if not self.execute(line.rstrip("\r\n")):
                    break
        finally:
            self._shutdown()
        return 0

    def execute(self, line):
        """Execute one command line. Returns False when the program should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: unmatched quotes in command.")
            return True
        if not tokens:
            return True
        handler = self._handlers.get(tokens[0].lower())
        if handler is None:
            print(f"Unknown command: {tokens[0]}. Type 'help' for a list of commands.")
            return True
        try:
            result = handler(tokens[1:])
        except FSError as exc:
            print(str(exc))
            return True
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
            return True
        return result is not False

    def _shutdown(self):
        if self.session_id is not None:
            try:
                self._logout_current()
            except Exception:
                pass

    # --------------------------------------------------------------- helpers
    def _require_login(self):
        if self.session_id is None or self.client is None:
            raise FSError("Not logged in. Use 'login <username> <password>' first.")

    def _logout_current(self):
        try:
            self.proxy.logout(self.session_id)
        finally:
            if self.client is not None:
                self.client.cleanup()
            self.client = None
            self.session_id = None
            self.username = None

    # -------------------------------------------------------------- handlers
    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_init(self, args):
        print(self.proxy.initialize())

    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.session_id is not None:
            raise FSError(f"Already logged in as {self.username}. Please logout first.")
        session_id = self.proxy.login(args[0], args[1])
        self.session_id = session_id
        self.username = args[0]
        self.client = Client(self.proxy)
        self.client.attach(session_id, args[0])
        print("Login successful.")

    def _cmd_logout(self, args):
        self._require_login()
        self._logout_current()
        print("Logged out.")

    def _cmd_create(self, args):
        self._require_login()
        if len(args) not in (1, 2):
            print("Usage: create <filename> <permission>")
            return
        permission = args[1].lower() if len(args) == 2 else "private"
        print(self.client.create_file(args[0], permission))

    def _cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def _cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def _cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        print(self.client.delete_file(args[0]))

    def _cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        keyword = args[0]
        print("Local cache matches:")
        cached = self.client.search_cache(keyword)
        if not cached:
            print("  (none)")
        for name in cached:
            print(f"  {name}")
        print("Storage matches:")
        results = self.proxy.search_files(self.session_id, keyword)
        if not results:
            print("  (none)")
        for item in results:
            print(f"  {item['name']}  owner={item['owner']}  permission={item['permission']}  "
                  f"replicas: {_fmt_replicas(item['replicas'])}")

    def _cmd_ls(self, args):
        self._require_login()
        target = args[0] if args else self.username
        files = self.proxy.list_files(self.session_id, target)
        print(f"Files of {target}:")
        if not files:
            print("  (no files)")
        for item in files:
            print(f"  {item['name']}  permission={item['permission']}  size={item['size']}  "
                  f"replicas: {_fmt_replicas(item['replicas'])}")

    def _cmd_clear_cache(self, args):
        self._require_login()
        print(self.client.clear_cache())

    def _cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for item in results:
            print(f"{item['file_id']}  owner={item['owner']}  status={item['status']}")
            for sid, state in sorted(item["replicas"].items()):
                print(f"    {sid}: {state}")
        print(f"Checked {len(results)} file(s).")

    def _cmd_status(self, args):
        st = self.proxy.status()
        print(f"Active Sessions: {len(st['active_sessions'])} / {st['max_clients']}")
        for sess in st["active_sessions"]:
            print(f"  {sess['username']} ({sess['client_id']}) since {sess['login_time']} "
                  f"[{sess['login_status']}]")
        print("Storage Servers:")
        for srv in st["servers"]:
            print(f"  {srv['server_id']}: {srv['status']} ({srv['file_count']} files)")
        print("File Distribution:")
        if not st["files"]:
            print("  (no files)")
        for item in st["files"]:
            print(f"  {item['file_id']}: {', '.join(item['replicas'])}")

    def _cmd_config(self, args):
        cfg = self.proxy.config()
        print("System Configuration:")
        print(f"  Storage server count: {cfg['storage_server_count']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity (files per client): {cfg['cache_capacity']}")
        print(f"  Operation timeout (seconds): {cfg['operation_timeout']}")

    def _cmd_cleanup(self, args):
        message = self.proxy.cleanup()
        if self.client is not None:
            self.client.cache_queue.clear()
        print(message)

    def _cmd_exit(self, args):
        self._shutdown()
        print("Goodbye.")
        return False


def run():
    return ShellApp().run()
