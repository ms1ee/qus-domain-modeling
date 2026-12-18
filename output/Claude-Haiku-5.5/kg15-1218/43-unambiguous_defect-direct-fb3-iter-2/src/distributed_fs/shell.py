"""Command loop: reads commands line by line from stdin until exit or end of input."""

import shlex
import sys
import time

from distributed_fs.client import Client
from distributed_fs.errors import AuthError, FSError, MaxClientsError
from distributed_fs.proxy import Proxy
from distributed_fs.system import cleanup_system, init_system

HELP_TEXT = """Commands:
  login <username> <password>        Log in
  logout                             Log out
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Show file details and content
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity and repair damaged copies
  status                             Show active clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize the system directory structure
  cleanup                            Delete all user data (config/ is preserved)
  help                               Show this help
  exit                               Log out if needed and exit"""

USAGE = {
    "login": "Usage: login <username> <password>",
    "create": "Usage: create <filename> <permission>",
    "read": "Usage: read <filename>",
    "write": 'Usage: write <filename> "<content>"',
    "delete": "Usage: delete <filename>",
    "search": "Usage: search <keyword>",
    "ls": "Usage: ls [username]",
}


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.commands = {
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

    @property
    def logged_in(self):
        return self.client.session_id is not None

    def _require_login(self):
        if not self.logged_in:
            raise AuthError("Please login first.")

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: unbalanced quotes in command.")
            return True
        if not tokens:
            return True
        name = tokens[0].lower()
        args = tokens[1:]
        if name in ("exit", "quit"):
            self.shutdown()
            print("Goodbye.")
            return False
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command: {tokens[0]}. Type 'help' for a list of commands.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
        return True

    def shutdown(self):
        if self.logged_in:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.session_id = None
            self.client.username = None
        self.client.shutdown()

    # ----- session commands -------------------------------------------------------

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print(USAGE["login"])
            return
        if self.logged_in:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        try:
            session_id = self.proxy.login(username, password)
        except AuthError:
            print("Login failed: invalid username or password.")
            return
        except MaxClientsError:
            print("Maximum number of clients reached.")
            return
        self.client.session_id = session_id
        self.client.username = username
        print(f"Login successful. Welcome, {username}.")

    def cmd_logout(self, args):
        self._require_login()
        self.proxy.logout(self.client.session_id)
        self.client.clear_cache()
        self.client.session_id = None
        self.client.username = None
        print("Logged out.")

    # ----- file commands ----------------------------------------------------------

    def cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            print(USAGE["create"])
            return
        name, permission = args
        self.proxy.create_file(self.client.session_id, name, permission)
        print("File created successfully.")

    def cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print(USAGE["read"])
            return
        name = args[0]
        info = self.proxy.authorize(self.client.session_id, name, "read")
        content = self.client.read_file(name)
        replicas = ", ".join(info["replicas"]) or "none"
        print(
            f"--- {info['name']} | owner: {info['owner']} | permission: {info['permission']} "
            f"| size: {info['size']} bytes | replicas: {replicas} ---"
        )
        print(content)
        print("--- end of file ---")

    def cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            print(USAGE["write"])
            return
        name = args[0]
        content = " ".join(args[1:])
        self.proxy.write_file(self.client.session_id, name, content)
        self.client.update_cache(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            print(USAGE["delete"])
            return
        name = args[0]
        self.proxy.delete_file(self.client.session_id, name)
        self.client.invalidate(name)
        print("File deleted successfully.")

    def cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            print(USAGE["search"])
            return
        keyword = args[0]
        local = self.client.search_cache(keyword)
        remote = self.proxy.search(self.client.session_id, keyword)
        if local:
            print("Local cache matches:")
            for name in local:
                print(f"  {name}")
        if remote:
            print("Storage matches:")
            for r in remote:
                print(
                    f"  {r['name']} (owner: {r['owner']}, permission: {r['permission']}, "
                    f"locations: {', '.join(r['locations'])})"
                )
        if not local and not remote:
            print("No matching files found.")

    def cmd_ls(self, args):
        self._require_login()
        if len(args) > 1:
            print(USAGE["ls"])
            return
        owner = args[0] if args else None
        rows = self.proxy.list_files(self.client.session_id, owner)
        if not rows:
            print("No files found.")
            return
        expected = int(self.proxy.system_config.get("replica_count", 2))
        print(f"{'FILE':<24}{'OWNER':<12}{'PERMISSION':<12}{'SIZE':>8}  DISTRIBUTION")
        for r in rows:
            where = ", ".join(r["locations"]) or "none"
            print(
                f"{r['name']:<24}{r['owner']:<12}{r['permission']:<12}{r['size']:>8}  "
                f"{where} ({len(r['locations'])}/{expected})"
            )

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    # ----- system commands --------------------------------------------------------

    def cmd_integrity(self, args):
        self._require_login()
        rows = self.proxy.integrity_check(self.client.session_id)
        if not rows:
            print("No files to check.")
            return
        for r in rows:
            before = ", ".join(f"{s}={v}" for s, v in sorted(r["before"].items())) or "-"
            after = ", ".join(f"{s}={v}" for s, v in sorted(r["after"].items())) or "-"
            line = f"{r['name']} (owner: {r['owner']}): {r['state']} | before: [{before}] | after: [{after}]"
            if r["repaired"]:
                line += f" | repaired: {', '.join(r['repaired'])}"
            print(line)

    def cmd_status(self, args):
        st = self.proxy.system_status()
        clients = st["active_clients"]
        print(f"Active clients: {len(clients)}/{st['max_clients']}")
        for c in clients:
            print(
                f"  {c['client_id']}  user={c['username']}  pid={c['pid']}  "
                f"since={_fmt_time(c['login_time'])}"
            )
        if not clients:
            print("  (none)")
        print("Storage servers:")
        for name, state in st["servers"].items():
            print(f"  {name}: {state}")
        print("File distribution:")
        if not st["files"]:
            print("  (no files)")
        for f in st["files"]:
            where = ", ".join(f["locations"]) or "none"
            print(f"  {f['identifier']} (owner: {f['owner']}): {where}")

    def cmd_config(self, args):
        cfg = self.proxy.config_summary()
        print("System configuration:")
        print(f"  Storage servers: {cfg['storage_servers']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity (files per client): {cfg['cache_size']}")
        print(f"  Operation timeout (seconds): {cfg['operation_timeout']}")

    def cmd_init(self, args):
        init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")


def run(stream=None):
    """Run the command loop until 'exit' or end of input."""
    stream = stream if stream is not None else sys.stdin
    shell = Shell()
    try:
        for raw in stream:
            if not shell.execute(raw.strip()):
                break
    finally:
        shell.shutdown()
    return 0
