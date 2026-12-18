"""Command line interface: reads commands from stdin and drives Proxy/Client."""
import re
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Available commands:
  login <username> <password>      Log in as a user
  logout                           Log out the current user
  create <filename> <permission>   Create a file (full, writable, readonly, private)
  read <filename>                  Read a file
  write <filename> "<content>"     Write text content to a file
  delete <filename>                Delete a file
  search <keyword>                 Search local cache and storage servers
  ls [username]                    List files of a user and their distribution
  clear-cache                      Clear the local cache
  integrity                        Check data integrity of all files
  status                           Show system status
  config                           Show system configuration
  init                             Initialize system directories
  cleanup                          Delete all user data (keeps config/)
  help                             Show this help
  exit                             Log out and exit"""

_WRITE_RE = re.compile(r"^(\S+)\s*(.*)$", re.DOTALL)


def _strip_quotes(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1]
    return text


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy or Proxy()
        self.client = Client(self.proxy)
        self._commands = {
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
        }

    # ----- command handlers (return False to stop the shell) -------------

    def _cmd_help(self, rest):
        print(HELP_TEXT)

    def _cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        _, message = self.client.login(args[0], args[1])
        print(message)

    def _cmd_logout(self, rest):
        self.client.logout()
        print("Logged out successfully.")

    def _cmd_create(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1].lower())
        print("File created successfully.")

    def _cmd_read(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def _cmd_write(self, rest):
        match = _WRITE_RE.match(rest.strip())
        if not match or not match.group(2):
            print('Usage: write <filename> "<content>"')
            return
        file_name = match.group(1)
        content = _strip_quotes(match.group(2))
        self.client.write_file(file_name, content)
        print("File written successfully.")

    def _cmd_delete(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        result = self.client.search(keyword)
        print(f"Search results for '{keyword}':")
        if not result["cache"] and not result["storage"]:
            print("No matching files found.")
            return
        for name in result["cache"]:
            print(f"  [local cache] {name}")
        for item in result["storage"]:
            replicas = ", ".join(item["replicas"]) or "none"
            print(f"  {item['name']} (owner: {item['owner']}, permission: "
                  f"{item['permission']}, replicas: {replicas})")

    def _cmd_ls(self, rest):
        args = rest.split()
        owner = args[0] if args else None
        entries = self.client.list_files(owner)
        print(f"Files of {owner or self.client.username}:")
        if not entries:
            print("No files found.")
            return
        for entry in entries:
            replicas = ", ".join(f"{s}={st}" for s, st in entry["replicas"].items())
            print(f"  {entry['name']:<20} owner={entry['owner']} "
                  f"permission={entry['permission']} size={entry['size']}B "
                  f"replicas: {replicas}")

    def _cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, rest):
        report = self.proxy.integrity_check()
        print("Integrity check report:")
        if not report:
            print("No files found.")
            return
        for item in report:
            replicas = ", ".join(f"{s}={st}" for s, st in item["replicas"].items())
            text = "ok" if item["valid_text"] else "invalid"
            print(f"  {item['file_id']}: {item['status']} | replicas: {replicas} | "
                  f"content: {text} | action: {item['action']}")

    def _cmd_status(self, rest):
        data = self.proxy.status()
        active = data["active_sessions"]
        print(f"Active Sessions: {len(active)} / {data['max_clients']}")
        for session in active:
            print(f"  client_{session.get('client_id')} user={session.get('username')} "
                  f"session={session.get('session_id')}")
        print("Storage Servers:")
        for name, state in data["servers"].items():
            print(f"  {name}: {state}")
        print("File Distribution:")
        if not data["files"]:
            print("  (no files)")
        for item in data["files"]:
            locations = ", ".join(item["replicas"]) or "none"
            print(f"  {item['file_id']}: {locations}")

    def _cmd_config(self, rest):
        info = self.proxy.config_info()
        print("System Configuration:")
        print(f"  Storage servers: {info['storage_server_count']} "
              f"({', '.join(info['storage_servers'])})")
        print(f"  Max clients: {info['max_clients']}")
        print(f"  Cache capacity: {info['cache_size']} files")
        print(f"  Operation timeout: {info['operation_timeout']:g} seconds")

    def _cmd_init(self, rest):
        self.proxy.init_system()
        print("System initialized.")

    def _cmd_cleanup(self, rest):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def _cmd_exit(self, rest):
        self.client.close()
        print("Goodbye.")
        return False

    # ----- driver ---------------------------------------------------------

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            return True
        parts = stripped.split(None, 1)
        command = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        handler = self._commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return True
        try:
            result = handler(rest)
        except FSError as exc:
            print(str(exc))
            return True
        except OSError as exc:
            print(f"System error: {exc}")
            return True
        return result is not False

    def run(self, stream=None):
        stream = stream or sys.stdin
        interactive = hasattr(stream, "isatty") and stream.isatty()
        try:
            while True:
                if interactive:
                    print("dfs> ", end="", flush=True)
                line = stream.readline()
                if not line:
                    break
                if not self.execute(line):
                    break
        finally:
            self.client.close()


def main(argv=None):
    shell = Shell()
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        shell.client.close()
    return 0
