"""Command-line interface reading commands line by line from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Available commands:
  login <username> <password>        Log in to the system
  logout                             Log out
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity of all files
  status                             Show system status
  config                             Show system configuration
  init                               Initialize the system directories
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Log out (if needed) and exit"""


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy or Proxy()
        self.client = Client(self.proxy)
        self.commands = {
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
            "exit": self.cmd_exit,
        }

    # ---------------------------------------------------------------- utils
    def _require_login(self):
        if not self.client.session_id:
            raise DFSError("Please login first.")
        return self.client.session_id

    def _end_session(self):
        if not self.client.session_id:
            return False
        try:
            self.proxy.logout(self.client.session_id)
        except DFSError:
            pass
        self.client.cleanup()
        self.client.session_id = None
        self.client.username = None
        return True

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        line = line.strip()
        if not line or line.startswith("#"):
            return True
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Error: invalid command syntax ({exc}).")
            return True
        name = tokens[0].lower()
        args = tokens[1:]
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command: {tokens[0]}. Type 'help' for available commands.")
            return True
        try:
            result = handler(args)
        except DFSError as exc:
            print(str(exc))
            return True
        except OSError as exc:
            print(f"System error: {exc}")
            return True
        return result is not False

    def run_stream(self, stream):
        while True:
            line = stream.readline()
            if line == "":
                break
            if not self.execute(line):
                break
        self._end_session()

    # ------------------------------------------------------------- commands
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return None
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Logout first.")
            return None
        username, password = args
        session_id = self.proxy.login(username, password, self.client.client_id)
        self.client.session_id = session_id
        self.client.username = username
        print("Login successful.")
        return None

    def cmd_logout(self, args):
        if not self._end_session():
            print("Not logged in.")
            return None
        print("Logged out.")
        return None

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return None
        session_id = self._require_login()
        name, permission = args
        self.proxy.create_file(session_id, name, permission.lower())
        print("File created successfully.")
        return None

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return None
        self._require_login()
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)
        return None

    def cmd_write(self, args):
        if len(args) != 2:
            print('Usage: write <filename> "<content>"')
            return None
        session_id = self._require_login()
        name, content = args
        self.proxy.write_file(session_id, name, content)
        self.client.update_cache(name, content)
        print("File written successfully.")
        return None

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return None
        session_id = self._require_login()
        name = args[0]
        self.proxy.delete_file(session_id, name)
        self.client.invalidate(name)
        print("File deleted successfully.")
        return None

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return None
        session_id = self._require_login()
        keyword = args[0]
        results = self.proxy.search_files(session_id, keyword)
        cached = [n for n in self.client.cached_names() if keyword.lower() in n.lower()]

        rows = {}
        for entry in results:
            locations = list(entry["replicas"])
            if entry["name"] in cached:
                locations.insert(0, "cache")
            rows[entry["identifier"]] = (entry, locations)
        for name in cached:
            if not any(item[0]["name"] == name for item in rows.values()):
                rows[f"cache:{name}"] = (
                    {"name": name, "owner": "-", "permission": "-"},
                    ["cache"],
                )

        if not rows:
            print("No files found.")
            return None
        print(f"Search results for '{keyword}':")
        for key in sorted(rows):
            entry, locations = rows[key]
            print(
                f"  {entry['name']} | owner: {entry['owner']} | permission: {entry['permission']}"
                f" | locations: {', '.join(locations)}"
            )
        return None

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return None
        session_id = self._require_login()
        target = args[0] if args else None
        files = self.proxy.list_files(session_id, target)
        label = target or self.client.username
        print(f"Files of {label}:")
        if not files:
            print("  No files found.")
            return None
        total = len(self.proxy.system_config["storage_servers"])
        cached_names = self.client.cached_names()
        for entry in files:
            cached = ""
            if entry["owner"] == self.client.username and entry["name"] in cached_names:
                cached = " [cached]"
            replicas = ", ".join(entry["replicas"]) or "none"
            print(
                f"  {entry['name']} | permission: {entry['permission']} | "
                f"replicas: {len(entry['replicas'])}/{total} ({replicas}){cached}"
            )
        return None

    def cmd_clear_cache(self, args):
        if args:
            print("Usage: clear-cache")
            return None
        self.client.clear_cache()
        print("Cache cleared.")
        return None

    def cmd_integrity(self, args):
        if args:
            print("Usage: integrity")
            return None
        reports = self.proxy.integrity_report()
        if not reports:
            print("No files to check.")
            return None
        print("Integrity check results:")
        consistent = 0
        for item in reports:
            if item["status"] == "CONSISTENT":
                consistent += 1
            replicas = ", ".join(f"{s}={state}" for s, state in item["replicas"].items())
            print(f"  {item['identifier']}: {item['status']} | replicas: {replicas}")
        print(f"Checked {len(reports)} file(s), {consistent} consistent.")
        return None

    def cmd_status(self, args):
        if args:
            print("Usage: status")
            return None
        st = self.proxy.status()
        print(f"Active Sessions: {len(st['active_sessions'])} / {st['max_clients']}")
        for session in st["active_sessions"]:
            print(
                f"  {session.get('client_id')} | user: {session.get('username')} | "
                f"logged in: {session.get('login_time')}"
            )
        print("Storage servers:")
        for name, state in st["servers"].items():
            print(f"  {name}: {state}")
        print("File distribution:")
        for name, count in st["distribution"].items():
            print(f"  {name}: {count} file(s)")
        print(f"Total files: {st['total_files']}")
        return None

    def cmd_config(self, args):
        if args:
            print("Usage: config")
            return None
        cfg = self.proxy.system_config
        print("System configuration:")
        print(f"  Storage servers: {len(cfg['storage_servers'])} ({', '.join(cfg['storage_servers'])})")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout: {cfg['operation_timeout_seconds']} seconds")
        return None

    def cmd_init(self, args):
        if args:
            print("Usage: init")
            return None
        self.proxy.initialize()
        print("System initialized.")
        return None

    def cmd_cleanup(self, args):
        if args:
            print("Usage: cleanup")
            return None
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleanup completed.")
        return None

    def cmd_help(self, args):
        print(HELP_TEXT)
        return None

    def cmd_exit(self, args):
        self._end_session()
        print("Goodbye.")
        return False


def run():
    shell = Shell()
    shell.run_stream(sys.stdin)
    return 0
