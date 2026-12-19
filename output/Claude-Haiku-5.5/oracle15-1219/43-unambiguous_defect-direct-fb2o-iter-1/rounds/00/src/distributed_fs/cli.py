"""Command line interface: reads commands line by line from stdin."""
import re
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.paths import SERVER_NAMES
from distributed_fs.proxy import Proxy

WRITE_PATTERN = re.compile(r'^\s*(\S+)\s+"(.*)"\s*$', re.DOTALL)

HELP_TEXT = """Commands:
  login <username> <password>       Log in
  logout                            Log out the current user
  create <filename> <permission>    Create a file (full | writable | readonly | private)
  read <filename>                   Read a file
  write <filename> "<content>"      Write text content to a file
  delete <filename>                 Delete a file
  search <keyword>                  Search files (cache and storage servers)
  ls [username]                     List a user's files and their distribution
  clear-cache                       Clear the local cache
  integrity                         Check integrity and consistency of all replicas
  status                            Show clients, storage servers and file distribution
  config                            Show system configuration
  init                              Create system directories and default configuration
  cleanup                           Delete all user data (configuration is kept)
  help                              Show this help
  exit                              Log out (if needed) and exit"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
            "help": self._help,
            "login": self._login,
            "logout": self._logout,
            "create": self._create,
            "read": self._read,
            "write": self._write,
            "delete": self._delete,
            "search": self._search,
            "ls": self._ls,
            "clear-cache": self._clear_cache,
            "integrity": self._integrity,
            "status": self._status,
            "config": self._config,
            "init": self._init,
            "cleanup": self._cleanup,
        }

    # ---------------------------------------------------------- dispatch

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        text = line.strip()
        if not text or text.startswith("#"):
            return True
        tokens = text.split(None, 1)
        command = tokens[0].lower()
        argument = tokens[1] if len(tokens) > 1 else ""
        if command in ("exit", "quit"):
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return True
        try:
            handler(argument)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")
        sys.stdout.flush()
        return True

    def shutdown(self):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FSError:
                pass

    def _require_login(self):
        if self.client.session_id is None:
            raise FSError("Please login first. Usage: login <username> <password>")

    def _sid(self):
        return self.client.session_id

    # ---------------------------------------------------------- handlers

    def _help(self, arg):
        print(HELP_TEXT)

    def _login(self, arg):
        parts = arg.split()
        if len(parts) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}.")
            return
        username, password = parts
        self.client.login(username, password)
        print(f"Login successful. Welcome, {username}!")

    def _logout(self, arg):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        username = self.client.username
        self.client.logout()
        print(f"Logged out {username}. Session closed.")

    def _create(self, arg):
        parts = arg.split()
        if len(parts) not in (1, 2):
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        name = parts[0]
        permission = parts[1] if len(parts) == 2 else "private"
        print(self.proxy.create_file(self._sid(), name, permission))

    def _read(self, arg):
        parts = arg.split()
        if len(parts) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        name = parts[0]
        content = self.client.read_file(name)
        try:
            info = self.proxy.file_info(self._sid(), name)
            print(f"--- {info['name']} | owner: {info['owner']} | permission: {info['permission']}"
                  f" | size: {info['size']} bytes ---")
        except FSError:
            print(f"--- {name} ---")
        print(content)
        print("--- end of file ---")

    def _write(self, arg):
        match = WRITE_PATTERN.match(arg)
        if not match:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        name = match.group(1)
        content = match.group(2).replace("\\n", "\n")
        result = self.proxy.write_file(self._sid(), name, content)
        self.client.update_cache(name, content)
        print(result)

    def _delete(self, arg):
        parts = arg.split()
        if len(parts) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        name = parts[0]
        result = self.proxy.delete_file(self._sid(), name)
        self.client.drop_cache(name)
        print(result)

    def _search(self, arg):
        keyword = arg.strip()
        if not keyword or len(keyword.split()) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        results = self.proxy.search(self._sid(), keyword)
        cached = [n for n in self.client.cached_names() if keyword.lower() in n.lower()]
        if not results and not cached:
            print("No files found.")
            return
        if cached:
            print("Local cache:")
            for name in cached:
                print(f"  {name}")
        if results:
            print("Storage servers:")
            for item in results:
                locations = ", ".join(item["servers"]) or "none"
                print(f"  {item['name']} (owner: {item['owner']}, permission: "
                      f"{item['permission']}) on: {locations}")

    def _ls(self, arg):
        parts = arg.split()
        if len(parts) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        rows = self.proxy.list_files(self._sid(), parts[0] if parts else None)
        if not rows:
            print("No files found.")
            return
        header = f"{'NAME':<24}{'OWNER':<10}{'PERMISSION':<12}{'SIZE':>8}  "
        header += "  ".join(f"{s:<12}" for s in SERVER_NAMES)
        print(header.rstrip())
        for row in rows:
            line = f"{row['name']:<24}{row['owner']:<10}{row['permission']:<12}{row['size']:>8}  "
            line += "  ".join(f"{row['replicas'].get(s, '-'):<12}" for s in SERVER_NAMES)
            print(line.rstrip())

    def _clear_cache(self, arg):
        self.client.clear_cache()
        print("Cache cleared.")

    def _integrity(self, arg):
        reports = self.proxy.integrity_check()
        if not reports:
            print("No files to check.")
            return
        for report in reports:
            print(f"{report['name']} (owner: {report['owner']}): {report['status']}")
            states = ", ".join(f"{s}={st}" for s, st in report["replicas"].items())
            if states:
                print(f"  replicas: {states}")
        print(f"Checked {len(reports)} file(s).")

    def _status(self, arg):
        status = self.proxy.system_status()
        print("Active clients:")
        if not status["clients"]:
            print("  none")
        for client in status["clients"]:
            print(f"  client {client['client_id']}: {client['username']} "
                  f"(logged in {client['login_time']})")
        print(f"  ({len(status['clients'])}/{status['max_clients']} slots used)")
        print("Storage servers:")
        for name, info in status["servers"].items():
            state = "online" if info["available"] else "offline"
            print(f"  {name}: {state}, {info['files']} replica(s)")
        print("File distribution:")
        if not status["files"]:
            print("  none")
        for item in status["files"]:
            locations = ", ".join(item["servers"]) or "none"
            print(f"  {item['name']} (owner: {item['owner']}): {locations}")

    def _config(self, arg):
        cfg = self.proxy.config_info()
        print("System configuration:")
        print(f"  storage servers: {cfg['storage_servers']}")
        print(f"  max clients: {cfg['max_clients']}")
        print(f"  cache capacity (files): {cfg['cache_size']}")
        print(f"  operation timeout (s): {cfg['operation_timeout']}")
        print(f"  max file size (KB): {cfg['max_file_size_kb']}")

    def _init(self, arg):
        print(self.proxy.init_system())

    def _cleanup(self, arg):
        print(self.proxy.cleanup_system())
        self.client.clear_cache(log=False)


def run():
    """Read commands from stdin until 'exit' or end of input."""
    shell = Shell()
    try:
        while True:
            line = sys.stdin.readline()
            if line == "":
                break
            if not shell.execute(line):
                break
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
        sys.stdout.flush()
    return 0
