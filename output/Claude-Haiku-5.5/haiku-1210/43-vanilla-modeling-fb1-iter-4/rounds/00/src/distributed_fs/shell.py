"""Command interpreter: reads commands line by line and executes them."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FsError
from distributed_fs.permissions import PERMISSION_LEVELS
from distributed_fs.proxy import Proxy

HELP_TEXT = """Available commands:
  login <username> <password>        Log in to the system
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all replicas
  status                             Show system status
  config                             Show system configuration
  init                               Initialize the system directories
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


class Shell:
    """Interactive command shell."""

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
        }

    @staticmethod
    def _split(line):
        try:
            return shlex.split(line)
        except ValueError:
            return line.split()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        tokens = self._split(line)
        if not tokens:
            return True
        command = tokens[0].lower()
        args = tokens[1:]
        if command == "exit":
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print("Unknown command: %s. Type 'help' for a list of commands." % command)
            return True
        try:
            handler(args)
        except FsError as exc:
            print(str(exc))
        except OSError as exc:
            print("Error: %s" % exc)
        sys.stdout.flush()
        return True

    def run(self, stream):
        interactive = stream is sys.stdin and sys.stdin.isatty()
        try:
            while True:
                if interactive:
                    prompt = "%s> " % (self.client.username or "dfs")
                    sys.stdout.write(prompt)
                    sys.stdout.flush()
                line = stream.readline()
                if line == "":
                    break
                if not self.execute(line.strip()):
                    break
        finally:
            self.client.shutdown()

    # ----- handlers ------------------------------------------------------

    def _cmd_login(self, args):
        if len(args) < 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print("Already logged in as %s. Please logout first." % self.client.username)
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def _cmd_logout(self, args):
        self.client.require_login()
        self.client.logout()
        print("Logged out successfully.")

    def _cmd_create(self, args):
        if len(args) < 2:
            print("Usage: create <filename> <permission>")
            return
        if args[1] not in PERMISSION_LEVELS:
            print("Invalid permission level. Use one of: %s." % ", ".join(PERMISSION_LEVELS))
            return
        self.client.require_login()
        print(self.client.create_file(args[0], args[1]))

    def _cmd_read(self, args):
        if len(args) < 1:
            print("Usage: read <filename>")
            return
        self.client.require_login()
        content = self.client.read_file(args[0])
        print("--- Content of %s ---" % args[0])
        sys.stdout.write(content)
        if content and not content.endswith("\n"):
            sys.stdout.write("\n")

    def _cmd_write(self, args):
        if len(args) < 1:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:]) if len(args) > 1 else ""
        self.client.require_login()
        print(self.client.write_file(args[0], content))

    def _cmd_delete(self, args):
        if len(args) < 1:
            print("Usage: delete <filename>")
            return
        self.client.require_login()
        print(self.client.delete_file(args[0]))

    def _cmd_search(self, args):
        if len(args) < 1:
            print("Usage: search <keyword>")
            return
        self.client.require_login()
        local = self.client.search_cache(args[0])
        remote = self.client.search_files(args[0])
        print("Local cache matches:")
        if not local:
            print("  (none)")
        for name in local:
            print("  %s" % name)
        print("Storage matches:")
        if not remote:
            print("  (none)")
        for row in remote:
            print("  %s (owner: %s, permission: %s, replicas: %s)" % (
                row["name"], row["owner"], row["permission"], ", ".join(row["replicas"]),
            ))

    def _cmd_ls(self, args):
        self.client.require_login()
        owner = args[0] if args else None
        rows = self.client.list_files(owner)
        if not rows:
            print("No files found.")
            return
        total = len(self.proxy.system_config["storage_servers"])
        print("%-24s %-12s %-10s %-8s %-30s %s" % ("NAME", "OWNER", "PERMISSION", "SIZE", "DISTRIBUTION", "STATUS"))
        for row in rows:
            replicas = row["replicas"]
            status = "OK" if len(replicas) >= total else "DEGRADED"
            print("%-24s %-12s %-10s %-8s %-30s %s" % (
                row["name"], row["owner"], row["permission"], "%dB" % row["size"],
                ", ".join(replicas), status,
            ))

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        result = self.proxy.integrity_check(self.client.session_id)
        files = result["files"]
        if not files:
            print("No files found.")
        for item in files:
            print("%s (owner: %s): %s [replicas: %s; missing: %s]" % (
                item["file"], item["owner"], item["status"],
                ", ".join(item["replicas"]) or "-",
                ", ".join(item["missing"]) or "-",
            ))
        if result["repaired"]:
            print("Recovered %d replica(s)." % len(result["repaired"]))
        else:
            print("No replicas needed recovery.")

    def _cmd_status(self, args):
        info = self.proxy.status()
        print("Active Sessions: %d / %d" % (info["active_sessions"], info["max_clients"]))
        for client in info["clients"]:
            print("  %s (user: %s, pid: %s)" % (client["client_id"], client["username"], client["pid"]))
        print("Storage servers:")
        for server, state in info["servers"].items():
            print("  %s: %s" % (server, state))
        if info["recovered_replicas"]:
            print("Recovered replicas: %d" % info["recovered_replicas"])
        print("File distribution (%d file(s)):" % info["file_count"])
        for server, names in info["distribution"].items():
            print("  %s: %s" % (server, ", ".join(names) if names else "(empty)"))

    def _cmd_config(self, args):
        cfg = self.proxy.config()
        print("System configuration:")
        print("  Storage servers: %d (%s)" % (cfg["storage_server_count"], ", ".join(cfg["storage_servers"])))
        print("  Maximum clients: %d" % cfg["max_clients"])
        print("  Cache capacity limit: %d files" % cfg["cache_size"])
        print("  Operation timeout threshold: %d seconds" % cfg["operation_timeout"])
        print("  Maximum file size: %d bytes" % cfg["max_file_size"])

    def _cmd_init(self, args):
        print(self.proxy.init_system())

    def _cmd_cleanup(self, args):
        message = self.proxy.cleanup_system(self.client.session_id)
        self.client.clear_cache()
        print(message)

    def _cmd_help(self, args):
        print(HELP_TEXT)


def main(argv=None):
    shell = Shell()
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        shell.client.shutdown()
    return 0
