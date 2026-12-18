"""Command-line interface: reads commands line by line and dispatches them."""

import re
import sys

from distributed_fs import config
from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

WRITE_PATTERN = re.compile(r'^(\S+)\s+"(.*)"\s*$', re.DOTALL)
_ESCAPE_RE = re.compile(r'\\(["\\nt])')
_ESCAPES = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out and clean up local session data
  create <filename> <permission>     Create a file (shared, writable, readonly, private)
  read <filename>                    Read a file (local cache is checked first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search the local cache and all storage servers
  ls [username]                      List a user's files with distribution status
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all replicas
  status                             Show storage server status and active sessions
  config                             Show system configuration
  init                               Initialize system directories and configuration
  cleanup                            Delete all user data (configuration is kept)
  help                               Show this help
  exit                               Log out if needed and exit"""


def _unescape(text):
    return _ESCAPE_RE.sub(lambda m: _ESCAPES[m.group(1)], text)


class Shell:
    def __init__(self, out=None):
        self.out = out or sys.stdout
        self.proxy = Proxy()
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

    # ------------------------------------------------------------- utilities

    def println(self, text=""):
        print(text, file=self.out)

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")

    def _args(self, rest, count, usage):
        args = rest.split()
        if len(args) != count:
            self.println(f"Usage: {usage}")
            return None
        return args

    def shutdown(self):
        """Log out and clean up resources if a session is active. Safe to call repeatedly."""
        if self.client.session_id:
            self.client.logout()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        parts = line.split(None, 1)
        if not parts:
            return True
        command = parts[0].lower()
        rest = parts[1].strip() if len(parts) > 1 else ""
        if command in ("exit", "quit"):
            self.shutdown()
            self.println("Goodbye.")
            return False
        handler = self.commands.get(command)
        if handler is None:
            self.println(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True
        try:
            handler(rest)
        except FSError as exc:
            self.println(exc.message)
        except Exception as exc:  # unexpected failure: keep the shell running
            self.println(f"Error: {exc}")
        return True

    # -------------------------------------------------------------- commands

    def cmd_help(self, rest):
        self.println(HELP_TEXT)

    def cmd_login(self, rest):
        args = self._args(rest, 2, "login <username> <password>")
        if args is None:
            return
        if self.client.session_id:
            self.println(f"Already logged in as {self.client.username}. Logout first.")
            return
        self.client.login(args[0], args[1])
        self.println("Login successful.")

    def cmd_logout(self, rest):
        if not self.client.session_id:
            self.println("Not logged in.")
            return
        self.client.logout()
        self.println("Logged out successfully.")

    def cmd_create(self, rest):
        args = self._args(rest, 2, "create <filename> <permission>")
        if args is None:
            return
        self._require_login()
        self.proxy.create_file(self.client.session_id, args[0], args[1])
        self.println("File created successfully.")

    def cmd_read(self, rest):
        args = self._args(rest, 1, "read <filename>")
        if args is None:
            return
        self._require_login()
        content = self.client.read_file(args[0])
        self.println(f"--- Content of {args[0]} ---")
        self.println(content)

    def cmd_write(self, rest):
        match = WRITE_PATTERN.match(rest)
        if not match:
            self.println('Usage: write <filename> "<content>"')
            return
        name = match.group(1)
        content = _unescape(match.group(2))
        self._require_login()
        self.client.write_file(name, content)
        self.println("File written successfully.")

    def cmd_delete(self, rest):
        args = self._args(rest, 1, "delete <filename>")
        if args is None:
            return
        self._require_login()
        self.client.delete_file(args[0])
        self.println("File deleted successfully.")

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword or len(keyword.split()) != 1:
            self.println("Usage: search <keyword>")
            return
        self._require_login()
        needle = keyword.lower()
        cached = [name for name in self.client.cached_names() if needle in name.lower()]
        remote = self.proxy.search(self.client.session_id, keyword)
        self.println(f"Search results for '{keyword}':")
        if not cached and not remote:
            self.println("No files found.")
            return
        for name in cached:
            self.println(f"  [local cache] {name}")
        for item in remote:
            self.println(
                f"  [storage] {item['name']}  owner={item['owner']}  "
                f"permission={item['permission']}  locations={','.join(item['replicas'])}"
            )

    def cmd_ls(self, rest):
        args = self._args_optional(rest, 1, "ls [username]")
        if args is None:
            return
        self._require_login()
        target = args[0] if args else self.client.username
        results = self.proxy.list_files(self.client.session_id, target)
        self.println(f"Files of {target}:")
        if not results:
            self.println("No files found.")
            return
        for item in results:
            self.println(
                f"  {item['name']}  owner={item['owner']}  permission={item['permission']}  "
                f"size={item['size']}  distribution={item['distribution']}"
            )

    def _args_optional(self, rest, maximum, usage):
        args = rest.split()
        if len(args) > maximum:
            self.println(f"Usage: {usage}")
            return None
        return args

    def cmd_clear_cache(self, rest):
        self.client.clear_cache()
        self.println("Cache cleared.")

    def cmd_integrity(self, rest):
        report = self.proxy.integrity_check()
        self.println("Integrity check report:")
        if not report:
            self.println("No files to check.")
            return
        for item in report:
            replicas = ", ".join(f"{s}={st}" for s, st in sorted(item["replicas"].items()))
            self.println(f"  {item['name']} (owner={item['owner']}): [{replicas}] -> {item['result']}")
        consistent = sum(1 for item in report if item["result"] == "consistent")
        self.println(f"Summary: {consistent}/{len(report)} files consistent.")

    def cmd_status(self, rest):
        status = self.proxy.status()
        self.println("Storage servers:")
        for server, state in sorted(status["servers"].items()):
            count = status["file_distribution"].get(server, 0)
            self.println(f"  {server}: {state} (replicas stored: {count})")
        self.println(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        self.println(f"Total files: {status['total_files']}")

    def cmd_config(self, rest):
        cfg = self.proxy.system_config
        servers = cfg["storage_servers"]
        self.println("System configuration:")
        self.println(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        self.println(f"  Maximum clients: {cfg['max_clients']}")
        self.println(f"  Cache capacity: {cfg['cache_size']} files")
        self.println(f"  Operation timeout: {cfg['operation_timeout']} seconds")

    def cmd_init(self, rest):
        config.initialize_system()
        self.println("System initialized.")

    def cmd_cleanup(self, rest):
        self.proxy.cleanup()
        self.client.clear_cache()
        self.println("System cleaned up.")


def run():
    """Read commands from stdin until 'exit' or end of input."""
    shell = Shell()
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not shell.execute(line):
                break
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
    return 0
