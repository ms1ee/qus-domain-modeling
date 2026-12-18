"""Command line interface reading commands from stdin."""
import shlex
import sys
import time

from .client import Client
from .config import cleanup_data, ensure_layout
from .errors import AuthError, FSError, ValidationError
from .permissions import PERMISSION_LEVELS
from .proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file (local cache first)
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files of a user and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all files
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Create the system directory structure
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Log out (if needed) and exit"""


def _fmt_time(value):
    if not value:
        return "-"
    try:
        return time.strftime("%H:%M:%S", time.localtime(float(value)))
    except (TypeError, ValueError, OSError):
        return "-"


class CommandShell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self.handlers = {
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

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _usage(text):
        raise ValidationError(f"Usage: {text}")

    def _need_login(self):
        if not self.client.session_id:
            raise AuthError("Not logged in. Use: login <username> <password>")

    def execute(self, line):
        line = line.strip()
        if not line:
            return
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Error: invalid command syntax ({exc}).")
            return
        if not tokens:
            return
        command, args = tokens[0].lower(), tokens[1:]
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"Error: {exc}")

    # ------------------------------------------------------------------ commands
    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_login(self, args):
        if len(args) != 2:
            self._usage("login <username> <password>")
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Use logout first.")
            return
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}!")

    def _cmd_logout(self, args):
        self._need_login()
        self.client.logout()
        print("Logged out successfully.")

    def _cmd_create(self, args):
        if len(args) != 2:
            self._usage("create <filename> <permission>")
        self._need_login()
        if args[1] not in PERMISSION_LEVELS:
            raise ValidationError("Invalid permission. Use one of: full, writable, readonly, private.")
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            self._usage("read <filename>")
        self._need_login()
        print(self.client.read_file(args[0]))

    def _cmd_write(self, args):
        if len(args) < 2:
            self._usage('write <filename> "<content>"')
        self._need_login()
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            self._usage("delete <filename>")
        self._need_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            self._usage("search <keyword>")
        self._need_login()
        result = self.client.search(args[0])
        print("Local cache matches:")
        if not result["cache"]:
            print("  (none)")
        for name in result["cache"]:
            print(f"  {name}")
        print("Storage server matches:")
        if not result["servers"]:
            print("  (none)")
        for row in result["servers"]:
            print(f"  {row['identifier']} owner={row['owner']} permission={row['permission']} "
                  f"servers={','.join(row['servers'])}")

    def _cmd_ls(self, args):
        if len(args) > 1:
            self._usage("ls [username]")
        self._need_login()
        rows = self.client.list_files(args[0] if args else None)
        if not rows:
            print("No files found.")
            return
        print(f"{'FILE':<24}{'OWNER':<12}{'PERMISSION':<12}{'SIZE':>8}  DISTRIBUTION")
        for row in rows:
            print(f"{str(row['file']):<24}{str(row['owner']):<12}{row['permission']:<12}"
                  f"{row['size']:>8}  {', '.join(row['replicas']) or 'none'}")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        rows = self.proxy.integrity_check()
        if not rows:
            print("No files to check.")
            return
        print("Integrity check results:")
        for row in rows:
            replicas = " ".join(f"{s}={v}" for s, v in row["replicas"].items())
            print(f"  {row['file']}: {row['status']} [{replicas}]")

    def _cmd_status(self, args):
        st = self.proxy.status()
        clients = st["active_clients"]
        print(f"Active clients: {len(clients)}/{st['max_clients']}")
        for c in clients:
            print(f"  {c.get('client_id')} user={c.get('username')} pid={c.get('pid')} "
                  f"since={_fmt_time(c.get('login_time'))}")
        print("Storage servers:")
        for name, info in st["storage_servers"].items():
            print(f"  {name}: {info['status']} ({info['files']} files)")
        print("File distribution:")
        rows = st["file_distribution"]
        if not rows:
            print("  (no files)")
        for row in rows:
            print(f"  {row['file']} (owner={row['owner']}) -> {', '.join(row['servers']) or 'none'}")

    def _cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg.get("storage_servers", [])
        print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {cfg.get('max_clients')}")
        print(f"Cache capacity: {cfg.get('cache_size')} files")
        print(f"Operation timeout: {cfg.get('operation_timeout')} seconds")

    def _cmd_init(self, args):
        ensure_layout()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.client.clear_cache()
        cleanup_data()
        print("System cleaned up.")

    def _cmd_exit(self, args):
        if self.client.session_id:
            self.client.logout()
        print("Goodbye.")
        self.running = False

    # ------------------------------------------------------------------ main loop
    def _shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass

    def run(self, stream=None):
        stream = stream if stream is not None else sys.stdin
        try:
            interactive = bool(stream.isatty())
        except (AttributeError, ValueError):
            interactive = False
        print("Simplified Distributed File System. Type 'help' for commands.")
        try:
            while self.running:
                if interactive:
                    sys.stdout.write("dfs> ")
                    sys.stdout.flush()
                line = stream.readline()
                if not line:
                    break
                self.execute(line)
        except KeyboardInterrupt:
            print()
        finally:
            self._shutdown()
        return 0


def main():
    shell = CommandShell()
    return shell.run(sys.stdin)
