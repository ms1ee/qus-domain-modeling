"""Command-line interface: reads commands line by line from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>          Log in as a user
  logout                               Log out
  create <filename> <permission>       Create a file (full, writable, readonly, private)
  read <filename>                      Read a file
  write <filename> "<content>"         Write content to a file
  delete <filename>                    Delete a file
  search <keyword>                     Search cache and storage servers
  ls [username]                        List files and their distribution
  clear-cache                          Clear the local cache
  integrity                            Check replica integrity and repair
  status                               Show clients, storage servers and file distribution
  config                               Show system configuration
  init                                 Initialize the system directories
  cleanup                              Delete user data, keep configuration
  help                                 Show this help
  exit                                 Exit the system"""


class CommandLineInterface:
    """Dispatches textual commands to the proxy and client."""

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
            "clear_cache": self.cmd_clear_cache,
            "integrity": self.cmd_integrity,
            "status": self.cmd_status,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
            "help": self.cmd_help,
            "exit": self.cmd_exit,
            "quit": self.cmd_exit,
        }

    # ----- main loop -----

    def run(self, stream=None):
        stream = stream or sys.stdin
        for raw in stream:
            line = raw.strip()
            if not line:
                continue
            keep_running = True
            try:
                keep_running = self.execute(line)
            except FSError as exc:
                print(exc)
            except Exception as exc:  # keep the shell alive on unexpected errors
                print(f"Error: {exc}")
            sys.stdout.flush()
            if keep_running is False:
                break
        self.shutdown()
        sys.stdout.flush()

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: invalid command syntax (check quotes).")
            return True
        if not tokens:
            return True
        command = tokens[0].lower()
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for the command list.")
            return True
        return handler(tokens[1:])

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass

    # ----- helpers -----

    def _session_id(self):
        if not self.client.session_id:
            raise FSError("Not logged in. Please login first.")
        return self.client.session_id

    # ----- commands -----

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return None
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}!")
        return None

    def cmd_logout(self, args):
        self.client.logout()
        print("Logged out successfully.")
        return None

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return None
        session_id = self._session_id()
        self.proxy.create_file(session_id, args[0], args[1])
        print("File created successfully.")
        return None

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return None
        session_id = self._session_id()
        self.proxy.check_access(session_id, args[0], "read")
        content = self.client.read_file(args[0])
        print(content)
        return None

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return None
        self._session_id()
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")
        return None

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return None
        self._session_id()
        self.client.delete_file(args[0])
        print("File deleted successfully.")
        return None

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return None
        session_id = self._session_id()
        keyword = args[0]
        storage_matches = self.proxy.search(session_id, keyword)
        names = set()
        for item in storage_matches:
            names.add(item["file_name"])
            locations = ", ".join(item["locations"]) or "none"
            print(f"[storage] {item['owner']}/{item['file_name']} "
                  f"permission={item['permission']} servers={locations}")
        for name in self.client.search_cache(keyword):
            if name not in names:
                print(f"[cache] {name}")
        if not storage_matches and not self.client.search_cache(keyword):
            print("No matching files found.")
        return None

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return None
        session_id = self._session_id()
        owner = args[0] if args else None
        files = self.proxy.list_files(session_id, owner)
        if not files:
            print("No files found.")
            return None
        server_count = len(self.proxy.system_config["storage_servers"])
        for entry in files:
            locations = entry.get("locations", [])
            replicas = ", ".join(locations) or "none"
            state = "complete" if len(locations) >= server_count else "degraded"
            print(f"{entry['file_name']}  owner={entry['owner']}  "
                  f"permission={entry['permission']}  size={entry['size']}  "
                  f"replicas={replicas}  status={state}")
        return None

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")
        return None

    def cmd_integrity(self, args):
        session_id = self._session_id()
        results = self.proxy.integrity(session_id)
        if not results:
            print("No files to check.")
            return None
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            missing = ", ".join(item["missing"]) or "none"
            mismatched = ", ".join(item["mismatched"]) or "none"
            repaired = ", ".join(item["repaired"]) or "none"
            print(f"{item['file_id']}: {item['status']} | replicas={locations} | "
                  f"missing={missing} | mismatched={mismatched} | repaired={repaired}")
        print("Integrity check complete.")
        return None

    def cmd_status(self, args):
        info = self.proxy.status()
        print("Active clients:")
        if not info["active_clients"]:
            print("  (none)")
        for client in info["active_clients"]:
            print(f"  {client['client_id']} user={client['username']} "
                  f"status={client['login_status']} login_time={client['login_time']}")
        print("Storage servers:")
        for name, state in info["storage_servers"].items():
            print(f"  {name}: {state}")
        print("File distribution:")
        if not info["files"]:
            print("  (no files)")
        for item in info["files"]:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['file_id']}: {locations}")
        return None

    def cmd_config(self, args):
        info = self.proxy.config_info()
        print(f"Storage server count: {info['storage_server_count']}")
        print(f"Maximum clients: {info['max_clients']}")
        print(f"Cache capacity limit: {info['cache_capacity_limit']}")
        print(f"Operation timeout (seconds): {info['operation_timeout']}")
        return None

    def cmd_init(self, args):
        self.proxy.init()
        print("System initialized.")
        return None

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up. User data removed; configuration preserved.")
        return None

    def cmd_help(self, args):
        print(HELP_TEXT)
        return None

    def cmd_exit(self, args):
        self.shutdown()
        print("Goodbye.")
        return False


def main():
    cli = CommandLineInterface()
    cli.run(sys.stdin)
    return 0
