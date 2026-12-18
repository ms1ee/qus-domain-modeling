"""Command line interface reading commands from stdin."""

import re
import sys

from distributed_fs.client import Client
from distributed_fs.locks import LockTimeout  # noqa: F401  (re-exported for error handling)
from distributed_fs.proxy import Proxy, ProxyError

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content (\\n inserts a newline)
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica consistency
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Create the directory structure
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Log out (if needed) and exit"""

_WRITE_RE = re.compile(r'^(\S+)\s+(["\'])(.*)\2$', re.DOTALL)


class Shell:
    def __init__(self, out=None):
        self.out = out or sys.stdout
        self.proxy = Proxy()
        self.client = Client(self.proxy)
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
        }

    def println(self, text=""):
        self.out.write(text + "\n")
        self.out.flush()

    def _require_login(self):
        if not self.client.is_logged_in():
            raise ProxyError("Please login first.")

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        line = line.strip()
        if not line:
            return True
        parts = line.split(None, 1)
        command = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        if command in ("exit", "quit"):
            return False
        handler = self.commands.get(command)
        if handler is None:
            self.println(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            handler(rest)
        except ProxyError as exc:
            self.println(str(exc))
        except Exception as exc:  # pylint: disable=broad-except
            self.println(f"Error: {exc}")
        return True

    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        self.println("Distributed file system ready. Type 'help' for commands.")
        while True:
            if interactive:
                self.out.write("dfs> ")
                self.out.flush()
            line = stream.readline()
            if not line:
                break
            if not self.execute(line):
                break
        self._shutdown()

    def _shutdown(self):
        if self.client.is_logged_in():
            try:
                self.client.logout()
            except Exception:  # pylint: disable=broad-except
                pass
        self.println("Goodbye.")

    # ----------------------------------------------------------- handlers

    def _cmd_help(self, rest):
        self.println(HELP_TEXT)

    def _cmd_login(self, rest):
        parts = rest.split()
        if len(parts) != 2:
            self.println("Usage: login <username> <password>")
            return
        if self.client.is_logged_in():
            self.println(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(parts[0], parts[1])
        self.println(f"Login successful. Welcome, {parts[0]}.")

    def _cmd_logout(self, rest):
        self._require_login()
        self.client.logout()
        self.println("Logged out.")

    def _cmd_create(self, rest):
        self._require_login()
        parts = rest.split()
        if len(parts) != 2:
            self.println("Usage: create <filename> <permission>")
            return
        self.client.create_file(parts[0], parts[1])
        self.println("File created successfully.")

    def _cmd_read(self, rest):
        self._require_login()
        parts = rest.split()
        if len(parts) != 1:
            self.println("Usage: read <filename>")
            return
        self.println(self.client.read_file(parts[0]))

    def _cmd_write(self, rest):
        self._require_login()
        match = _WRITE_RE.match(rest.strip())
        if not match:
            self.println('Usage: write <filename> "<content>"')
            return
        file_name = match.group(1)
        content = match.group(3).replace("\\n", "\n")
        self.client.write_file(file_name, content)
        self.println("File written successfully.")

    def _cmd_delete(self, rest):
        self._require_login()
        parts = rest.split()
        if len(parts) != 1:
            self.println("Usage: delete <filename>")
            return
        self.client.delete_file(parts[0])
        self.println("File deleted successfully.")

    def _cmd_search(self, rest):
        self._require_login()
        keyword = rest.strip()
        if not keyword:
            self.println("Usage: search <keyword>")
            return
        results = self.client.search_files(keyword)
        if not results:
            self.println("No matching files found.")
            return
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            self.println(f"{item['file']}  owner={item['owner']}  "
                         f"permission={item['permission']}  locations={locations}")

    def _cmd_ls(self, rest):
        self._require_login()
        parts = rest.split()
        owner = parts[0] if parts else None
        rows = self.client.list_files(owner)
        if not rows:
            self.println("No files found.")
            return
        self.println(f"{'FILE':<20} {'OWNER':<10} {'PERMISSION':<11} {'SIZE':>8}  DISTRIBUTION")
        for row in rows:
            distribution = ", ".join(f"{name}={state}"
                                     for name, state in sorted(row["distribution"].items()))
            self.println(f"{row['file']:<20} {row['owner']:<10} {row['permission']:<11} "
                         f"{row['size']:>8}  {distribution}")

    def _cmd_clear_cache(self, rest):
        self.client.clear_cache()
        self.println("Cache cleared.")

    def _cmd_integrity(self, rest):
        report = self.proxy.integrity_check()
        if not report:
            self.println("No files to check.")
            return
        consistent_count = 0
        for item in report:
            before = ", ".join(f"{k}={v}" for k, v in sorted(item["before"].items()))
            after = ", ".join(f"{k}={v}" for k, v in sorted(item["after"].items()))
            if item["error"]:
                self.println(f"{item['identifier']}: skipped ({item['error']})")
                continue
            status = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            if item["consistent"]:
                consistent_count += 1
            line = f"{item['identifier']}: before[{before}] after[{after}] {status}"
            if item["recovered"]:
                line += f" recovered={','.join(item['recovered'])}"
            self.println(line)
        self.println(f"Integrity check complete: {consistent_count}/{len(report)} files consistent.")

    def _cmd_status(self, rest):
        status = self.proxy.status()
        self.println(f"Active clients: {len(status['clients'])}/{status['max_clients']}")
        for client in status["clients"]:
            self.println(f"  {client['client_id']} user={client['username']} "
                         f"status={client['status']} since={client['login_time']}")
        self.println("Storage servers:")
        for server in status["servers"]:
            self.println(f"  {server['name']}: {server['status']}, files={server['files']}")
        self.println("File distribution:")
        if not status["files"]:
            self.println("  (no files)")
        for item in status["files"]:
            replicas = ", ".join(item["replicas"]) or "none"
            self.println(f"  {item['file']} (owner {item['owner']}): {replicas}")

    def _cmd_config(self, rest):
        cfg = self.proxy.get_config()
        self.println("System configuration:")
        self.println(f"  Storage servers: {len(cfg['storage_servers'])} "
                     f"({', '.join(cfg['storage_servers'])})")
        self.println(f"  Maximum clients: {cfg['max_clients']}")
        self.println(f"  Cache capacity limit: {cfg['cache_size']} files")
        self.println(f"  Operation timeout: {cfg['operation_timeout']} seconds")
        self.println(f"  Maximum file size: {cfg['max_file_size']} bytes")

    def _cmd_init(self, rest):
        self.proxy.init_system()
        self.println("System initialized.")

    def _cmd_cleanup(self, rest):
        self.proxy.cleanup_system()
        self.client.cache_queue.clear()
        self.println("System cleaned up.")


def main(argv=None):
    shell = Shell()
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        pass
    return 0
