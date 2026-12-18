"""Command-line shell reading commands from stdin."""
import re
import shlex
import sys

from .client import Client
from .common import FSError
from .proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out
  create <filename> [permission]     Create a file (writable, readonly, private, full)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List files of a user and their distribution
  clear-cache                        Clear local cache
  integrity                          Check replica integrity of all files
  status                             Show sessions, storage servers and distribution
  config                             Show system configuration
  init                               Initialize directory structure
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Log out (if needed) and exit"""

_WRITE_PATTERN = re.compile(r'^write\s+(\S+)\s+"(.*)"$', re.DOTALL)
_ESCAPES = {"n": "\n", '"': '"', "\\": "\\"}


def _unescape(text):
    return re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), "\\" + m.group(1)),
                  text, flags=re.DOTALL)


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self._commands = {
            "help": self._help,
            "login": self._login,
            "logout": self._logout,
            "create": self._create,
            "read": self._read,
            "delete": self._delete,
            "search": self._search,
            "ls": self._ls,
            "clear-cache": self._clear_cache,
            "clear_cache": self._clear_cache,
            "integrity": self._integrity,
            "status": self._status,
            "config": self._config,
            "init": self._init,
            "cleanup": self._cleanup,
        }

    # ----- dispatch ---------------------------------------------------------
    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            return True
        try:
            if stripped.split(None, 1)[0].lower() == "write":
                self._write(stripped)
                return True
            tokens = shlex.split(stripped)
        except ValueError:
            print("Error: invalid command syntax.")
            return True
        except FSError as exc:
            print(str(exc))
            return True
        command, args = tokens[0].lower(), tokens[1:]
        if command in ("exit", "quit"):
            self.shutdown()
            print("Exiting system.")
            return False
        handler = self._commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        return True

    def shutdown(self):
        if self.client.session_id is not None:
            self.client.logout()
        else:
            self.client.cleanup_local()

    def _need_login(self):
        if self.client.session_id is None:
            raise FSError("Not logged in. Please login first.")

    # ----- handlers ---------------------------------------------------------
    def _help(self, args):
        print(HELP_TEXT)

    def _login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def _logout(self, args):
        self._need_login()
        self.client.logout()
        print("Logged out.")

    def _create(self, args):
        self._need_login()
        if len(args) not in (1, 2):
            print("Usage: create <filename> [permission]")
            return
        permission = args[1] if len(args) == 2 else "private"
        print(self.client.create_file(args[0], permission))

    def _read(self, args):
        self._need_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def _write(self, line):
        self._need_login()
        match = _WRITE_PATTERN.match(line)
        if match:
            file_name, content = match.group(1), _unescape(match.group(2))
        else:
            tokens = shlex.split(line)
            if len(tokens) < 3:
                print('Usage: write <filename> "<content>"')
                return
            file_name, content = tokens[1], " ".join(tokens[2:])
        print(self.client.write_file(file_name, content))

    def _delete(self, args):
        self._need_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        print(self.client.delete_file(args[0]))

    def _search(self, args):
        self._need_login()
        if not args:
            print("Usage: search <keyword>")
            return
        keyword = " ".join(args)
        result = self.client.search(keyword)
        if not result["cache"] and not result["servers"]:
            print("No matching files found.")
            return
        print(f"Search results for '{keyword}':")
        for name in result["cache"]:
            print(f"  [cache] {name}")
        for item in result["servers"]:
            print(f"  [server] {item['owner']}/{item['name']} ({item['permission']}) "
                  f"on {', '.join(item['replicas'])}")

    def _ls(self, args):
        self._need_login()
        owner = args[0] if args else None
        files = self.client.list_files(owner)
        target = owner or self.client.username
        if not files:
            print(f"No files found for {target}.")
            return
        print(f"Files of {target}:")
        print("  name | permission | size | replicas")
        for item in files:
            print(f"  {item['name']} | {item['permission']} | {item['size']} bytes | "
                  f"{', '.join(item['replicas'])}")

    def _clear_cache(self, args):
        print(self.client.clear_cache())

    def _integrity(self, args):
        self._need_login()
        records = self.proxy.integrity_check(self.client.session_id)
        if not records:
            print("No files to check.")
            return
        print("Integrity check:")
        for rec in records:
            status = "CONSISTENT" if rec["consistent"] else "INCONSISTENT"
            replicas = ", ".join(f"{s}={st}" for s, st in rec["replicas"].items())
            print(f"  {rec['file']}: {status} | {replicas}")

    def _status(self, args):
        status = self.proxy.system_status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage servers:")
        for name, info in status["servers"].items():
            print(f"  {name}: {info['status']} (files: {info['files']})")
        print("File distribution:")
        if not status["distribution"]:
            print("  (no files)")
        for file_id, servers in status["distribution"].items():
            print(f"  {file_id}: {', '.join(servers)}")

    def _config(self, args):
        cfg = self.proxy.config_info()
        print("System configuration:")
        print(f"  Storage servers: {cfg['storage_servers']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout: {int(cfg['operation_timeout'])} seconds")

    def _init(self, args):
        self.proxy.initialize()
        print("System initialized.")

    def _cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up.")


def run(stdin=None):
    shell = Shell()
    stream = stdin if stdin is not None else sys.stdin
    try:
        for line in stream:
            if not shell.execute(line):
                break
    except KeyboardInterrupt:
        print()
    finally:
        shell.shutdown()
    return 0
