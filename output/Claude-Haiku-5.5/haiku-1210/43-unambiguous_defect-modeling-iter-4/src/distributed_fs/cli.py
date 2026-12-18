"""Command line interface: reads commands from stdin line by line."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.protocol import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity and repair damage
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize the system directories
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Exit the system"""


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = None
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

    # ------------------------------------------------------------------
    def run(self, stream=None):
        stream = stream if stream is not None else sys.stdin
        try:
            interactive = stream.isatty()
        except (AttributeError, ValueError):
            interactive = False
        try:
            while True:
                if interactive:
                    print("fs> ", end="", flush=True)
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        except KeyboardInterrupt:
            pass
        finally:
            self._shutdown()
        return 0

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        try:
            args = shlex.split(line)
        except ValueError:
            print("Invalid command syntax: unbalanced quotes.")
            return True
        if not args:
            return True
        command, params = args[0].lower(), args[1:]
        if command == "exit":
            self._shutdown()
            print("Goodbye.")
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True
        try:
            handler(params)
        except FSError as exc:
            print(exc.message)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def _shutdown(self):
        if self.client is not None:
            try:
                self.proxy.logout(self.client.session_id)
            finally:
                self.client.close()
                self.client = None

    def _require_client(self):
        if self.client is None or not self.client.session_id:
            raise FSError("Not logged in. Please use the login command first.")
        return self.client

    # ------------------------------------------------------------------
    def _help(self, params):
        print(HELP_TEXT)

    def _login(self, params):
        if len(params) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client is not None:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = params
        session_id = self.proxy.login(username, password)
        client = Client(self.proxy)
        client.attach_session(session_id, username)
        self.client = client
        print(f"Login successful. Welcome, {username}!")

    def _logout(self, params):
        if self.client is None:
            print("Not logged in.")
            return
        self._shutdown()
        print("Logout successful.")

    def _create(self, params):
        if len(params) != 2:
            print("Usage: create <filename> <permission>")
            return
        client = self._require_client()
        self.proxy.create_file(client.session_id, params[0], params[1])
        print("File created successfully.")

    def _read(self, params):
        if len(params) != 1:
            print("Usage: read <filename>")
            return
        client = self._require_client()
        content = client.read_file(params[0])
        print(content)

    def _write(self, params):
        if len(params) < 2:
            print('Usage: write <filename> "<content>"')
            return
        client = self._require_client()
        content = " ".join(params[1:])
        client.write_file(params[0], content)
        print("File written successfully.")

    def _delete(self, params):
        if len(params) != 1:
            print("Usage: delete <filename>")
            return
        client = self._require_client()
        client.delete_file(params[0])
        print("File deleted successfully.")

    def _search(self, params):
        if len(params) != 1:
            print("Usage: search <keyword>")
            return
        client = self._require_client()
        cached = client.cached_matches(params[0])
        print("Local cache matches:")
        if cached:
            for name in cached:
                print(f"  {name}")
        else:
            print("  (none)")
        matches = self.proxy.search(client.session_id, params[0])
        print("Storage server matches:")
        if not matches:
            print("  (none)")
        for item in matches:
            servers = ", ".join(item["servers"])
            print(f"  {item['file']} (owner: {item['owner']}) on {servers}")

    def _ls(self, params):
        client = self._require_client()
        owner = params[0] if params else None
        rows = self.proxy.list_files(client.session_id, owner)
        if not rows:
            print("No files found.")
            return
        print(f"{'FILE':<32} {'OWNER':<10} {'PERMISSION':<11} {'SIZE':>8}  REPLICAS")
        for row in rows:
            replicas = ", ".join(row["replicas"]) if row["replicas"] else "none"
            print(f"{row['file']:<32} {row['owner']:<10} {row['permission']:<11} "
                  f"{row['size']:>8}  {replicas}")

    def _clear_cache(self, params):
        client = self._require_client()
        client.clear_cache()
        print("Cache cleared.")

    def _integrity(self, params):
        reports = self.proxy.integrity_check()
        if not reports:
            print("No files to check.")
            return
        for report in reports:
            state = "CONSISTENT" if report["consistent"] else "INCONSISTENT"
            print(f"{report['file']}: {state}")
            for server, status in report["replicas"].items():
                print(f"  {server}: {status}")
            if report["recovered"]:
                print(f"  recovered replicas: {', '.join(report['recovered'])}")

    def _status(self, params):
        info = self.proxy.status()
        max_clients = self.proxy.system_config["max_clients"]
        clients = info["clients"]
        print(f"Active clients ({len(clients)}/{max_clients}):")
        if not clients:
            print("  (none)")
        for item in clients:
            print(f"  {item['client_id']}  user={item['username']}  pid={item['pid']}  "
                  f"login={item['login_time']}")
        print("Storage servers:")
        for server, state in info["servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        if not info["files"]:
            print("  (no files)")
        for file_id, servers in info["files"].items():
            locations = ", ".join(servers) if servers else "none"
            print(f"  {file_id}: {locations}")

    def _config(self, params):
        cfg = self.proxy.system_config
        print("System configuration:")
        print(f"  storage server count: {cfg['storage_server_count']}")
        print(f"  maximum client count: {cfg['max_clients']}")
        print(f"  cache capacity limit: {cfg['cache_size']}")
        print(f"  operation timeout (seconds): {cfg['operation_timeout']}")

    def _init(self, params):
        self.proxy.init_system()
        print("System initialized.")

    def _cleanup(self, params):
        self.proxy.cleanup_system()
        if self.client is not None:
            self.client.clear_cache()
        print("System cleaned up.")


def main(argv=None):
    shell = Shell()
    return shell.run()
