"""Interactive command shell reading commands line by line from stdin."""
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        log in (user1/password123, user2/password234, user3/password345)
  logout                             log out of the current session
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>                    read a file (local cache first)
  write <filename> "<content>"       write text content to a file
  delete <filename>                  delete a file
  search <keyword>                   search local cache and storage servers
  ls [username]                      list files of a user and their distribution
  clear-cache                        clear the local cache
  integrity                          check integrity and replica consistency of all files
  status                             show clients, storage servers and file distribution
  config                             show core system configuration
  init                               initialize system directories and configuration
  cleanup                            delete all user data (config is preserved)
  help                               show this help
  exit                               log out (if needed) and exit"""


def _format_map(values):
    return ", ".join(f"{key}={value}" for key, value in values.items())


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
        }

    # --------------------------------------------------------------- loop
    def run(self, stream=None):
        stream = stream or sys.stdin
        interactive = hasattr(stream, "isatty") and stream.isatty()
        print("Distributed file system ready. Type 'help' for commands.")
        try:
            while True:
                if interactive:
                    sys.stdout.write(f"{self.client.username or 'guest'}> ")
                    sys.stdout.flush()
                line = stream.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self._shutdown()
        return 0

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        parts = line.split(None, 1)
        command = parts[0].lower()
        rest = parts[1].strip() if len(parts) > 1 else ""
        if command in ("exit", "quit"):
            self._shutdown()
            print("Goodbye.")
            return False
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for the command list.")
            return True
        try:
            handler(rest)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"Error: {exc}")
        return True

    def _shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.disconnect()

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first. Usage: login <username> <password>")

    # ----------------------------------------------------------- commands
    def cmd_help(self, rest):
        print(HELP_TEXT)

    def cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Use logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.client.attach(session_id, username)
        print(f"Login successful. Welcome, {username}!")

    def cmd_logout(self, rest):
        self._require_login()
        self.proxy.logout(self.client.session_id)
        self.client.disconnect()
        print("Logged out.")

    def cmd_create(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        name, permission = args
        print(self.client.create_file(name, permission.lower()))

    def cmd_read(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- {name} [source: {self.client.last_source}] ---")
        print(content)
        print(f"--- end of {name} ---")

    def cmd_write(self, rest):
        tokens = rest.split(None, 1)
        usage = 'Usage: write <filename> "<content>"'
        if len(tokens) < 2:
            print(usage)
            return
        name = tokens[0]
        raw = tokens[1].strip()
        if len(raw) < 2 or raw[0] != '"' or raw[-1] != '"':
            print("Content must be enclosed in double quotes. " + usage)
            return
        content = raw[1:-1].replace('\\"', '"').replace("\\n", "\n")
        self._require_login()
        print(self.client.write_file(name, content))

    def cmd_delete(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        print(self.client.delete_file(args[0]))

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        self._require_login()
        cache_hits = self.client.search_cache(keyword)
        print(f"Local cache matches ({len(cache_hits)}):")
        for name in cache_hits:
            print(f"  {name}")
        server_hits = self.proxy.search_files(self.client.session_id, keyword)
        print(f"Storage matches ({len(server_hits)}):")
        for item in server_hits:
            print(
                f"  {item['file_id']} owner={item['owner']} permission={item['permission']} "
                f"locations: {_format_map(item['locations'])}"
            )

    def cmd_ls(self, rest):
        args = rest.split()
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        target = args[0] if args else None
        files = self.proxy.list_files(self.client.session_id, target)
        owner = target or self.client.username
        print(f"Files of {owner} ({len(files)}):")
        for item in files:
            print(
                f"  {item['file_name']} permission={item['permission']} size={item['size']} bytes "
                f"created={item['created']} distribution: {_format_map(item['distribution'])}"
            )

    def cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        report = self.proxy.integrity_check(self.client.session_id)
        if not report:
            print("No files to check.")
            return
        consistent = 0
        for item in report:
            if item["status"] == "CONSISTENT":
                consistent += 1
            print(f"{item['file_id']}: {item['status']} | replicas: {_format_map(item['states'])}")
        print(f"Checked {len(report)} file(s), {consistent} consistent.")

    def cmd_status(self, rest):
        status = self.proxy.system_status(self.client.session_id)
        clients = status["clients"]
        print(f"Active clients ({len(clients)}/{status['max_clients']}):")
        if not clients:
            print("  (none)")
        for info in clients:
            marker = " (this client)" if info["session_id"] == self.client.session_id else ""
            print(
                f"  user={info['username']} pid={info['pid']} "
                f"session={info['session_id'][:8]} login={info['login_time']}{marker}"
            )
        print("Storage servers:")
        for name, info in status["servers"].items():
            state = "ONLINE" if info["healthy"] else "OFFLINE"
            print(f"  {name}: {state} files={info['files']} path={info['path']}")
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for item in status["files"]:
            replicas = ", ".join(item["replicas"]) or "none"
            print(f"  {item['file_id']} (owner {item['owner']}): replicas on {replicas}")
        print(
            f"Local cache: {len(self.client.cache_queue)}/{self.client.cache_size} files, "
            f"hit rate {self.client.hit_rate():.1f}%"
        )

    def cmd_config(self, rest):
        cfg = self.proxy.get_config()
        print("System configuration:")
        print(f"  storage servers: {cfg['storage_server_count']}")
        print(f"  max clients: {cfg['max_clients']}")
        print(f"  cache capacity: {cfg['cache_size']} files")
        print(f"  operation timeout: {cfg['operation_timeout']} seconds")

    def cmd_init(self, rest):
        print(self.proxy.init_system())

    def cmd_cleanup(self, rest):
        print(self.proxy.cleanup_system())
        self.client.clear_cache()
