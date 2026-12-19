"""Command-line interface reading commands from stdin."""
import re
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

WRITE_PATTERN = re.compile(r'^write\s+(\S+)\s+"(.*)"$', re.DOTALL)

HELP_TEXT = """Available commands:
  login <username> <password>        Log in to the system
  logout                             Log out
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file (cache first)
  write <filename> "<content>"       Write text content ("\\n" inserts a newline)
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity of all files
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize the system directories
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Log out and exit"""


class CommandInterface:
    """Parses and executes one command line at a time."""

    def __init__(self, proxy, client):
        self.proxy = proxy
        self.client = client
        self.closed = False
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
    def _args(text):
        return text.split()[1:]

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")

    def execute(self, line):
        """Execute one line. Returns False when the program should stop."""
        text = line.strip()
        if not text:
            return True
        command = text.split(None, 1)[0].lower()
        if command == "exit":
            self._cmd_exit()
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True
        try:
            handler(text)
        except FSError as exc:
            print(exc.message)
        except Exception as exc:  # keep the session alive on unexpected errors
            print(f"Error: {exc}")
        return True

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------
    def _cmd_login(self, text):
        args = self._args(text)
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.client.attach(session_id, username)
        print(f"Login successful. Welcome, {username}.")

    def _cmd_logout(self, text):
        self._require_login()
        self.proxy.logout(self.client.session_id)
        self.client.detach()
        print("Logout successful.")

    def _cmd_create(self, text):
        args = self._args(text)
        if len(args) != 2:
            print("Usage: create <filename> <permission>  (full, writable, readonly, private)")
            return
        self._require_login()
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, text):
        args = self._args(text)
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        content = self.client.read_file(args[0])
        print(f"--- file: {args[0]} | size: {len(content.encode('utf-8'))} bytes | source: {self.client.last_source} ---")
        print(content)
        print("--- end of file ---")

    def _cmd_write(self, text):
        match = WRITE_PATTERN.match(text)
        if not match:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        name = match.group(1)
        content = match.group(2).replace("\\n", "\n")
        self.client.write_file(name, content)
        print("File written successfully.")

    def _cmd_delete(self, text):
        args = self._args(text)
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, text):
        args = self._args(text)
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        result = self.client.search(args[0])
        print(f"Storage server matches ({len(result['server'])}):")
        for item in result["server"]:
            print(f"  {item['name']}  owner={item['owner']}  permission={item['permission']}  "
                  f"replicas={','.join(item['replicas'])}")
        print(f"Local cache matches ({len(result['cached'])}):")
        for name in result["cached"]:
            print(f"  {name}")

    def _cmd_ls(self, text):
        args = self._args(text)
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        files = self.client.list_files(args[0] if args else None)
        if not files:
            print("No files found.")
            return
        print(f"{'FILE':<30} {'OWNER':<12} {'SIZE':>8}  {'PERMISSION':<10} DISTRIBUTION")
        for item in files:
            print(f"{item['name']:<30} {item['owner']:<12} {item['size']:>8}  "
                  f"{item['permission']:<10} {','.join(item['replicas']) or 'none'}")

    def _cmd_clear_cache(self, text):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, text):
        self._require_login()
        report = self.client.integrity_check()
        if not report:
            print("No files to check.")
            return
        for item in report:
            print(f"{item['name']} (owner={item['owner']}): {item['status']}")
            for replica in item["replicas"]:
                digest = replica["digest"][:12] if replica["digest"] else "-"
                print(f"    {replica['server']}: {replica['state']} digest={digest}")

    def _cmd_status(self, text):
        status = self.proxy.system_status()
        clients = status["active_clients"]
        print(f"Active clients ({len(clients)}):")
        if not clients:
            print("  none")
        for record in clients:
            print(f"  {record.get('client_id')}  user={record.get('username')}  "
                  f"status={record.get('login_status')}  login_time={record.get('login_time')}")
        print("Storage servers:")
        for server_id, state in status["storage_servers"].items():
            print(f"  {server_id}: {state}")
        print(f"File distribution ({len(status['files'])} file(s)):")
        if not status["files"]:
            print("  none")
        for item in status["files"]:
            print(f"  {item['file_id']}  owner={item['owner']}  size={item['size']}  "
                  f"replicas={','.join(item['replicas'])}")

    def _cmd_config(self, text):
        cfg = self.proxy.system_config
        servers = cfg.get("storage_servers", [])
        print("System configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Maximum clients: {cfg.get('max_clients')}")
        print(f"  Cache capacity limit: {cfg.get('cache_size')} files")
        print(f"  Operation timeout threshold: {cfg.get('operation_timeout')} seconds")

    def _cmd_init(self, text):
        self.proxy.initialize()
        print("System initialized.")

    def _cmd_cleanup(self, text):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up.")

    def _cmd_help(self, text):
        print(HELP_TEXT)

    def _cmd_exit(self):
        self.shutdown()
        print("Exiting system.")

    def shutdown(self):
        """Log out if needed and release client resources (idempotent)."""
        if self.closed:
            return
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
        self.client.close()
        self.closed = True


def run_cli(stream=None):
    """Read commands line by line until exit or end of input."""
    source = stream or sys.stdin
    proxy = Proxy()
    client = Client(proxy)
    interface = CommandInterface(proxy, client)
    try:
        while True:
            line = source.readline()
            if line == "":
                break
            if not interface.execute(line):
                break
    except KeyboardInterrupt:
        print()
    finally:
        interface.shutdown()
    return 0
