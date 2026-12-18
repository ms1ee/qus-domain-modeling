"""Interactive command-line interface. Each process is one client."""
import shlex
import sys

from distributed_fs import config_store
from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>      Log in (up to 3 concurrent clients)
  logout                           Log out and clear the local cache
  create <filename> <permission>   Create a file (full|writable|readonly|private)
  read <filename>                  Read a file (local cache first)
  write <filename> "<content>"     Overwrite a file with text content
  delete <filename>                Delete a file
  search <keyword>                 Search local cache and storage servers
  ls [username]                    List files and their distribution status
  clear-cache                      Clear the local cache
  integrity                        Check replica integrity and repair damage
  status                           Show clients, storage servers, file distribution
  config                           Show system configuration
  init                             Initialize the directory structure
  cleanup                          Delete user data (config/ is preserved)
  help                             Show this help
  exit                             Log out (if needed) and exit
"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = None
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

    # ------------------------------------------------------- loop
    def run(self, stream):
        for raw_line in stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                parts = shlex.split(line)
            except ValueError:
                print("Error: unbalanced quotes in command.")
                continue
            command, args = parts[0].lower(), parts[1:]
            if command == "exit":
                break
            handler = self.handlers.get(command)
            if handler is None:
                print(f"Unknown command: {command}. Type 'help' for a list of commands.")
                continue
            try:
                handler(args)
            except FSError as exc:
                print(str(exc))
            except OSError as exc:
                print(f"System error: {exc}")
        self._shutdown()

    def _shutdown(self):
        if self.client is not None:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.clear_cache()
            self.client = None
        print("Goodbye.")

    def _require_client(self):
        if self.client is None:
            raise FSError("Please login first: login <username> <password>")
        return self.client

    # ------------------------------------------------------ commands
    def cmd_help(self, args):
        print(HELP_TEXT, end="")

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client is not None:
            print(f"Already logged in as {self.client.username}. Use logout first.")
            return
        username, password = args
        session_id, client_id = self.proxy.login(username, password)
        client = Client(self.proxy)
        client.session_id = session_id
        client.username = username
        self.client = client
        print(f"Login successful. Welcome, {username}! ({client_id})")

    def cmd_logout(self, args):
        if self.client is None:
            print("You are not logged in.")
            return
        try:
            self.proxy.logout(self.client.session_id)
        except FSError:
            pass
        self.client.clear_cache()
        self.client = None
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        client = self._require_client()
        self.proxy.create_file(client.session_id, args[0], args[1].lower())
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        client = self._require_client()
        name = args[0]
        self.proxy.authorize(client.session_id, name, "read")
        content = client.read_file(name)
        print(f"--- {name} ---")
        print(content)
        print("--- end ---")

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        client = self._require_client()
        name = args[0]
        content = " ".join(args[1:])
        self.proxy.write_file(client.session_id, name, content)
        client.update_cache(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        client = self._require_client()
        self.proxy.delete_file(client.session_id, args[0])
        client.drop(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        client = self._require_client()
        keyword = args[0]
        cached = client.search_cache(keyword)
        print("Local cache matches:")
        if cached:
            for name in cached:
                print(f"  {name}")
        else:
            print("  (none)")
        results = self.proxy.search(client.session_id, keyword)
        print("Storage server matches:")
        if not results:
            print("  (none)")
        for item in results:
            locations = ", ".join(s for s, present in item["locations"].items() if present)
            print(f"  {item['name']} (owner: {item['owner']}, on: {locations or 'none'})")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        client = self._require_client()
        owner = args[0] if args else None
        entries = self.proxy.list_files(client.session_id, owner)
        if not entries:
            print("No files found.")
            return
        print(f"{'OWNER':<10} {'NAME':<22} {'PERMISSION':<11} {'SIZE':>8} {'CACHED':<7} DISTRIBUTION")
        for entry in entries:
            cached = "yes" if entry["name"] in client.cache_queue else "no"
            distribution = " ".join(
                f"{server}={'yes' if present else 'no'}"
                for server, present in entry["locations"].items()
            )
            print(f"{entry['owner']:<10} {entry['name']:<22} {entry['permission']:<11} "
                  f"{entry['size']:>8} {cached:<7} {distribution}")

    def cmd_clear_cache(self, args):
        client = self._require_client()
        client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        session_id = self.client.session_id if self.client else None
        reports = self.proxy.integrity(session_id)
        if not reports:
            print("No files to check.")
            return
        counts = {}
        for report in reports:
            states = " ".join(f"{server}={state}" for server, state in report["states"].items())
            print(f"{report['identifier']}: {states} -> {report['status']}")
            counts[report["status"]] = counts.get(report["status"], 0) + 1
        print("Summary: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))

    def cmd_status(self, args):
        status = self.proxy.status()
        print("Active clients:")
        if not status["active_clients"]:
            print("  (none)")
        for rec in status["active_clients"]:
            print(f"  {rec.get('client_id')} | user={rec.get('username')} | "
                  f"{rec.get('login_status')} | since {rec.get('login_time')}")
        print("Storage servers:")
        for server, info in status["servers"].items():
            print(f"  {server}: {info['status']} ({info['path']})")
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for item in status["files"]:
            distribution = " ".join(
                f"{server}={'yes' if present else 'no'}"
                for server, present in item["locations"].items()
            )
            print(f"  {item['identifier']} (owner: {item['owner']}): {distribution}")

    def cmd_config(self, args):
        config = dict(config_store.DEFAULT_SYSTEM)
        config.update(self.proxy.system_config)
        print("System configuration:")
        print(f"  Storage server count:      {config.get('storage_server_count')}")
        print(f"  Maximum client count:      {config.get('max_clients')}")
        print(f"  Cache capacity limit:      {config.get('cache_size')} files")
        print(f"  Operation timeout:         {config.get('operation_timeout')} seconds")

    def cmd_init(self, args):
        self.proxy.initialize()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        if self.client is not None:
            self.client.clear_cache()
        print("System data cleaned up. Configuration files preserved.")


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0
