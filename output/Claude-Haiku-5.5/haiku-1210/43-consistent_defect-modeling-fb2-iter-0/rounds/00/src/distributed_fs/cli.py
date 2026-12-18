"""Command-line interface: reads commands line by line from stdin."""
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError, SessionError, ValidationError
from distributed_fs.paths import ensure_base_dirs
from distributed_fs.permissions import DEFAULT_LEVEL
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: writable | readonly | private
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls [username]
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""


def _yes_no(value):
    return "yes" if value else "no"


class Shell:
    def __init__(self, proxy=None):
        ensure_base_dirs()
        self.proxy = proxy or Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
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
            "help": self.cmd_help,
        }

    # ---------------------------------------------------------------- loop

    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        while True:
            if interactive:
                print("> ", end="", flush=True)
            raw = stream.readline()
            if raw == "":
                break
            line = raw.strip()
            if not line:
                continue
            parts = line.split(None, 1)
            command = parts[0].lower()
            rest = parts[1] if len(parts) > 1 else ""
            if command in ("exit", "quit"):
                print("Goodbye.")
                break
            handler = self.handlers.get(command)
            if handler is None:
                print(f"Unknown command: {command}. Type 'help' for the command list.")
                continue
            try:
                handler(rest)
            except FSError as error:
                print(str(error))
            except OSError as error:
                print(f"Error: {error}")
            sys.stdout.flush()
        self._shutdown()

    def _shutdown(self):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FSError:
                pass

    def _require_session(self):
        if self.client.session_id is None:
            raise SessionError()
        return self.client.session_id

    @staticmethod
    def _one_arg(rest, usage):
        parts = rest.split()
        if len(parts) != 1:
            raise ValidationError(f"Usage: {usage}")
        return parts[0]

    # ------------------------------------------------------------ commands

    def cmd_login(self, rest):
        parts = rest.split()
        if len(parts) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Use logout first.")
            return
        self.client.login(parts[0], parts[1])
        print("Login successful.")

    def cmd_logout(self, rest):
        if self.client.session_id is None:
            raise SessionError()
        self.client.logout()
        print("Logged out.")

    def cmd_create(self, rest):
        parts = rest.split()
        if not 1 <= len(parts) <= 2:
            print("Usage: create <filename> <permission>")
            return
        permission = parts[1] if len(parts) == 2 else DEFAULT_LEVEL
        session_id = self._require_session()
        self.proxy.create_file(session_id, parts[0], permission)
        print("File created successfully.")

    def cmd_read(self, rest):
        name = self._one_arg(rest, "read <filename>")
        self._require_session()
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)

    @staticmethod
    def _parse_write(rest):
        parts = rest.split(None, 1)
        if len(parts) < 2:
            raise ValidationError('Usage: write <filename> "<content>"')
        name = parts[0]
        content = parts[1].strip()
        if len(content) >= 2 and content[0] == '"' and content[-1] == '"':
            content = content[1:-1]
        content = content.replace("\\n", "\n")
        return name, content

    def cmd_write(self, rest):
        name, content = self._parse_write(rest)
        self._require_session()
        self.client.write_file(name, content)
        print("File written successfully.")

    def cmd_delete(self, rest):
        name = self._one_arg(rest, "delete <filename>")
        session_id = self._require_session()
        self.proxy.delete_file(session_id, name)
        self.client.invalidate(name)
        print("File deleted successfully.")

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword:
            raise ValidationError("Usage: search <keyword>")
        session_id = self._require_session()
        results = self.proxy.search_files(session_id, keyword)
        cached = [n for n in self.client.cached_names() if keyword.lower() in n.lower()]
        if not results and not cached:
            print("No matching files found.")
            return
        print(f"Search results for '{keyword}':")
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['file_id']} (owner={item['owner']}, "
                  f"permission={item['permission']}, locations={locations})")
        for name in cached:
            print(f"  {name} [local cache]")

    def cmd_ls(self, rest):
        owner = rest.strip() or None
        session_id = self._require_session()
        files = self.proxy.list_files(session_id, owner)
        if not files:
            print("No files found.")
            return
        print(f"Files of {owner or self.client.username}:")
        for item in files:
            replicas = ", ".join(f"{s}={v}" for s, v in item["replicas"].items())
            print(f"  {item['name']} owner={item['owner']} permission={item['permission']} "
                  f"size={item['size']} replicas: {replicas}")

    def cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        reports = self.proxy.integrity_check()
        if not reports:
            print("No files to check.")
            return
        for report in reports:
            replicas = ", ".join(f"{s}={v}" for s, v in report.replica_states.items())
            print(f"{report.file_name} | exists: {_yes_no(report.file_exists)} | "
                  f"intact: {_yes_no(report.content_intact)} | "
                  f"status: {report.replica_consistency_status} | replicas: {replicas}")

    def cmd_status(self, rest):
        status = self.proxy.system_status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage Servers:")
        for server in status["servers"]:
            print(f"  {server['server']}: {server['health']}, files={server['files']}")
        print(f"Total files: {status['total_files']}")

    def cmd_config(self, rest):
        config = self.proxy.system_config
        print("System configuration:")
        print(f"  Storage server count: {len(config['storage_servers'])}")
        print(f"  Maximum client count: {config['max_clients']}")
        print(f"  Cache capacity limit: {config['cache_size']} files")
        print(f"  Operation timeout threshold: {config['operation_timeout']} seconds")

    def cmd_init(self, rest):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, rest):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def cmd_help(self, rest):
        print(HELP_TEXT)


def main(stream=None):
    shell = Shell()
    shell.run(stream or sys.stdin)
