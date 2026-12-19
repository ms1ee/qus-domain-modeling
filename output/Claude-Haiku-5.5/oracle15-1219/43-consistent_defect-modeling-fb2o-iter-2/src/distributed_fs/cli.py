"""Interactive command interpreter reading commands from stdin."""
import re
import sys

from distributed_fs.client import Client
from distributed_fs.config import ensure_system_layout
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in
  logout                             Log out
  create <filename> <permission>     Create file (writable, readonly, private)
  read <filename>                    Read file
  write <filename> "<content>"       Write file
  delete <filename>                  Delete file
  search <keyword>                   Search files
  ls [username]                      List files of a user
  clear-cache                        Clear local cache
  integrity                          Check replica integrity
  status                             Show system status
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""

_WRITE_QUOTED_RE = re.compile(r'^(\S+)\s+"(.*)"\s*$')
_WRITE_RAW_RE = re.compile(r"^(\S+)\s+(.*)$")


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self._handlers = {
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

    # ----------------------------------------------------------- driver

    def run(self, lines):
        try:
            for raw in lines:
                if not self.handle(raw):
                    break
        finally:
            self.shutdown()

    def handle(self, raw):
        """Process one command line. Returns False when the system should exit."""
        line = raw.strip()
        if not line:
            return True
        parts = line.split(None, 1)
        command = parts[0].lower()
        rest = parts[1].strip() if len(parts) > 1 else ""
        if command == "exit":
            print("Exiting system.")
            return False
        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return True
        try:
            handler(rest)
        except FSError as exc:
            print(exc.message)
        return True

    def shutdown(self):
        if self.client.session_id:
            self.proxy.logout(self.client.session_id)
            self.client.logout()

    def _require_session(self):
        if not self.client.session_id:
            raise FSError("Please login first.", 401)
        return self.client.session_id

    # --------------------------------------------------------- commands

    def _cmd_login(self, rest):
        parts = rest.split()
        if len(parts) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = parts
        session_id = self.proxy.login(username, password, self.client.client_id)
        self.client.login(session_id, username)
        print("Login successful.")

    def _cmd_logout(self, rest):
        session_id = self._require_session()
        self.proxy.logout(session_id)
        self.client.logout()
        print("Logged out successfully.")

    def _cmd_create(self, rest):
        parts = rest.split()
        if len(parts) != 2:
            print("Usage: create <filename> <permission>")
            return
        session_id = self._require_session()
        self.proxy.create_file(session_id, parts[0], parts[1])
        print("File created successfully.")

    def _cmd_read(self, rest):
        parts = rest.split()
        if len(parts) != 1:
            print("Usage: read <filename>")
            return
        file_name = parts[0]
        session_id = self._require_session()
        if self.client.is_cached(file_name):
            # Permission is verified even for cache hits.
            self.proxy.authorize(session_id, file_name, "read")
        content = self.client.read_file(file_name)
        print(f"--- Content of {file_name} ---")
        print(content)

    def _cmd_write(self, rest):
        match = _WRITE_QUOTED_RE.match(rest)
        if match is not None:
            file_name, content = match.group(1), match.group(2)
        else:
            raw = _WRITE_RAW_RE.match(rest)
            if raw is None:
                print('Usage: write <filename> "<content>"')
                return
            file_name, content = raw.group(1), raw.group(2).strip()
            if len(content) >= 2 and content[0] == content[-1] == '"':
                content = content[1:-1]
        content = content.replace('\\"', '"').replace("\\n", "\n")
        session_id = self._require_session()
        self.proxy.write_file(session_id, file_name, content)
        self.client.write_cache(file_name, content)
        print("File written successfully.")

    def _cmd_delete(self, rest):
        parts = rest.split()
        if len(parts) != 1:
            print("Usage: delete <filename>")
            return
        session_id = self._require_session()
        self.proxy.delete_file(session_id, parts[0])
        self.client.drop(parts[0])
        print("File deleted successfully.")

    def _cmd_search(self, rest):
        parts = rest.split()
        if len(parts) != 1:
            print("Usage: search <keyword>")
            return
        keyword = parts[0]
        session_id = self._require_session()
        results = self.proxy.search(session_id, keyword)
        indexed_names = {item["file_name"] for item in results}
        local_only = [name for name in self.client.search_cache(keyword) if name not in indexed_names]
        if not results and not local_only:
            print("No matching files found.")
            return
        for item in results:
            locations = ",".join(item["locations"]) or "none"
            cached = "yes" if self.client.is_cached(item["file_name"]) else "no"
            print(
                f"  {item['file_name']}  owner={item['owner']}  permission={item['permission']}  "
                f"locations={locations}  cached={cached}"
            )
        for name in local_only:
            print(f"  {name}  (local cache only)")

    def _cmd_ls(self, rest):
        session_id = self._require_session()
        parts = rest.split()
        target = parts[0] if parts else self.client.username
        rows = self.proxy.list_files(session_id, target)
        print(f"Files of {target}:")
        if not rows:
            print("No files found.")
            return
        for row in rows:
            distribution = ", ".join(f"{sid}={state}" for sid, state in row["distribution"].items())
            print(
                f"  {row['file_name']}  owner={row['owner']}  permission={row['permission']}  "
                f"size={row['size']}  [{distribution}]"
            )

    def _cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, rest):
        report = self.proxy.integrity(self.client.session_id)
        if not report:
            print("No files to check.")
            return
        for entry in report:
            print(f"{entry['file_name']} (owner={entry['owner']}): {entry['status']}")
            for sid, state in entry["replicas"].items():
                print(f"  {sid}: {state}")

    def _cmd_status(self, rest):
        status = self.proxy.system_status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage servers:")
        for server in status["servers"]:
            state = "healthy" if server["healthy"] else "unhealthy"
            print(f"  {server['server_id']}: {state}, replicas={server['replicas']}")
        print(f"Total files: {status['file_count']}")

    def _cmd_config(self, rest):
        summary = self.proxy.config_summary()
        print(f"Storage server count: {summary['storage_server_count']}")
        print(f"Maximum clients: {summary['max_clients']}")
        print(f"Cache capacity limit: {summary['cache_capacity']} files")
        print(f"Operation timeout threshold: {summary['operation_timeout']} seconds")

    def _cmd_init(self, rest):
        ensure_system_layout()
        print("System initialized.")

    def _cmd_cleanup(self, rest):
        if self.client.session_id:
            self.proxy.logout(self.client.session_id)
            self.client.logout()
        self.proxy.cleanup()
        print("System cleaned up.")

    def _cmd_help(self, rest):
        print(HELP_TEXT)


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0
