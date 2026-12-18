"""Interactive command shell. Commands are read line by line from stdin."""
import re
import sys

from distributed_fs.client import Client
from distributed_fs.errors import ProxyError
from distributed_fs.proxy import Proxy

WRITE_RE = re.compile(r"^\s*(\S+)\s*(.*)$", re.DOTALL)
ESCAPES = {"n": "\n", "t": "\t"}

HELP_TEXT = """Commands:
  login <username> <password>        Log in (users are defined in config/users.json)
  logout                             Log out and clear the local cache
  create <filename> <permission>     Create a file; permission: full | writable | readonly | private
  read <filename>                    Read a file (local cache first)
  write <filename> "<content>"       Overwrite a file with text (\\n and \\t escapes are supported)
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity and repair damaged replicas
  status                             Show active clients, storage servers and file distribution
  config                             Show system configuration
  init                               Create the directory structure
  cleanup                            Delete user data (configuration is preserved)
  help                               Show this help
  exit                               Log out (if needed) and exit

Permission levels:
  full      owner and other users may read, write and delete
  writable  owner and other users may read and write, but not delete
  readonly  owner may do everything; other users may only read
  private   only the owner may access the file
"""


def parse_content(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ('"', "'"):
        raw = raw[1:-1]
    return re.sub(r"\\(.)", lambda m: ESCAPES.get(m.group(1), m.group(1)), raw, flags=re.DOTALL)


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = None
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
            "clear_cache": self.cmd_clear_cache,
            "integrity": self.cmd_integrity,
            "status": self.cmd_status,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
            "help": self.cmd_help,
        }

    # ------------------------------------------------------------ dispatch

    def logged_in(self):
        return self.client is not None and self.client.session_id is not None

    def _require_login(self):
        if not self.logged_in():
            raise ProxyError("Please login first.", 401)
        return self.client

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        if cmd in ("exit", "quit"):
            return False
        handler = self.commands.get(cmd)
        if handler is None:
            print(f"Unknown command: {cmd}. Type 'help' for a list of commands.")
            return True
        try:
            handler(rest)
        except ProxyError as exc:
            print(exc.message)
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
        return True

    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        try:
            while True:
                if interactive:
                    sys.stdout.write("dfs> ")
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
            self.shutdown()

    def shutdown(self):
        if self.client is not None:
            self.client.logout()
            self.client = None

    # ------------------------------------------------------------ commands

    def cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.logged_in():
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        client = Client(self.proxy)
        client.login(args[0], args[1])
        self.client = client
        print(f"Login successful. Welcome, {args[0]}!")

    def cmd_logout(self, rest):
        if not self.logged_in():
            print("Not logged in.")
            return
        self.client.logout()
        self.client = None
        print("Logged out successfully.")

    def cmd_create(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        client = self._require_login()
        client.create_file(args[0], args[1].lower())
        print("File created successfully.")

    def cmd_read(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        client = self._require_login()
        content = client.read_file(args[0])
        print(content)

    def cmd_write(self, rest):
        match = WRITE_RE.match(rest)
        if not match or not match.group(2).strip():
            print('Usage: write <filename> "<content>"')
            return
        file_name = match.group(1)
        content = parse_content(match.group(2))
        client = self._require_login()
        client.write_file(file_name, content)
        print("File written successfully.")

    def cmd_delete(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        client = self._require_login()
        client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        client = self._require_login()
        result = client.search(keyword)
        if not result["cache"] and not result["servers"]:
            print("No files found.")
            return
        for name in result["cache"]:
            print(f"[cache] {name}")
        for row in result["servers"]:
            locations = ", ".join(row["locations"]) or "none"
            print(f"[server] {row['file_name']} owner={row['owner']} "
                  f"permission={row['permission']} size={row['size']} locations={locations}")

    def cmd_ls(self, rest):
        args = rest.split()
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        client = self._require_login()
        rows = client.list_files(args[0] if args else None)
        if not rows:
            print("No files found.")
            return
        print(f"{'FILE':<24}{'OWNER':<12}{'PERMISSION':<12}{'SIZE':<8}{'REPLICAS':<22}CACHED")
        for row in rows:
            locations = ", ".join(row["locations"]) or "none"
            print(f"{row['file_name']:<24}{row['owner']:<12}{row['permission']:<12}"
                  f"{row['size']:<8}{locations:<22}{'yes' if row['cached'] else 'no'}")

    def cmd_clear_cache(self, rest):
        client = self.client if self.client is not None else Client(self.proxy)
        client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        for row in report:
            replicas = " ".join(f"{name}={state}" for name, state in sorted(row["replicas"].items()))
            print(f"{row['file_name']} (owner: {row['owner']}): {row['status']} | {replicas}")
        print("Integrity check completed.")

    def cmd_status(self, rest):
        info = self.proxy.status()
        print("Active clients:")
        if not info["active_clients"]:
            print("  (none)")
        for client in info["active_clients"]:
            print(f"  {client['client_id']}  user={client['username']}  "
                  f"session={client['session_id'][:8]}  login={client['login_time']}  "
                  f"pid={client['pid']}")
        print("Storage servers:")
        for server in info["storage_servers"]:
            print(f"  {server['name']}: {server['status']} ({server['directory']})")
        print("File distribution:")
        if not info["files"]:
            print("  (no files)")
        for item in info["files"]:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['owner']}/{item['file_name']}: {locations}")

    def cmd_config(self, rest):
        cfg = self.proxy.config()
        print(f"Storage server count: {cfg['storage_server_count']}")
        print(f"Maximum client count: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout threshold: {cfg['operation_timeout']} seconds")

    def cmd_init(self, rest):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, rest):
        self.proxy.cleanup_system()
        if self.logged_in():
            self.client.clear_cache()
        print("System cleaned up. Configuration files preserved.")

    def cmd_help(self, rest):
        print(HELP_TEXT)


def main(stream=None):
    shell = Shell()
    shell.run(stream if stream is not None else sys.stdin)
    return 0
