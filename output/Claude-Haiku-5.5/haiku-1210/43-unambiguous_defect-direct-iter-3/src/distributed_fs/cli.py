"""Command interpreter. Reads commands line by line from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

PROMPT = "dfs> "

HELP_TEXT = """Commands:
  login <username> <password>        Log in (maximum 3 concurrent clients)
  logout                             Log out the current user
  create <filename> <permission>     Create a file: full | writable | readonly | private
  read <filename>                    Read a file (local cache first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files and their replica distribution
  clear-cache                        Clear the local cache
  integrity                          Check replicas and recover damaged ones
  status                             Show clients, storage servers and distribution
  config                             Show system configuration
  init                               Create the directory structure
  cleanup                            Delete all user data (configuration is kept)
  help                               Show this help
  exit                               Log out and exit"""


def _isatty(stream):
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy or Proxy()
        self.client = Client(self.proxy)
        self.commands = {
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

    # ------------------------------------------------------------ main loop
    def run(self, stream):
        interactive = _isatty(stream)
        try:
            while True:
                if interactive:
                    sys.stdout.write(PROMPT)
                    sys.stdout.flush()
                raw = stream.readline()
                if raw == "":
                    break
                keep_going = True
                try:
                    keep_going = self.execute(raw.strip())
                except FSError as exc:
                    print(exc.message)
                except Exception as exc:  # keep the shell alive on unexpected errors
                    print(f"Error: {exc}")
                if not keep_going:
                    break
        finally:
            self.shutdown()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        if not line:
            return True
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax: check quotes.")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        if command in ("exit", "quit"):
            return False
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True
        handler(args)
        return True

    def shutdown(self):
        self.client.close()
        print("Goodbye.")

    # -------------------------------------------------------------- handlers
    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        info = self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {info['username']}! (client {info['client_id']})")

    def _cmd_logout(self, args):
        self.client.logout()
        print("Logged out successfully.")

    def _cmd_create(self, args):
        if len(args) not in (1, 2):
            print("Usage: create <filename> <permission>")
            return
        permission = args[1] if len(args) == 2 else self.proxy.system_config.get("default_permission", "private")
        file_id = self.client.create_file(args[0], permission)
        print("File created successfully.")
        print(f"  id: {file_id}, permission: {permission}")

    def _cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        info = self.client.last_read_info or {}
        print(f"--- {info.get('file_id', args[0])} | version {info.get('version')} | source: {info.get('source')} ---")
        print(content)

    def _cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        result = self.client.search(args[0])
        print("Local cache matches:")
        if not result["cache"]:
            print("  (none)")
        for name in result["cache"]:
            print(f"  {name}")
        print("Storage server matches:")
        if not result["storage"]:
            print("  (none)")
        for item in result["storage"]:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['file_id']}  owner={item['owner']}  permission={item['permission']}  locations=[{locations}]")

    def _cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        owner = args[0] if args else None
        entries = self.client.list_files(owner)
        label = owner or self.client.username
        print(f"Files owned by {label}:")
        if not entries:
            print("  (no files)")
        for entry in entries:
            locations = ", ".join(entry["locations"]) or "none"
            print(
                f"  {entry['name']}  permission={entry['permission']}  size={entry['size']}B  "
                f"version={entry['version']}  replicas={entry['replica_status']} [{locations}]"
            )

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        for item in report:
            states = " ".join(f"{server}={state}" for server, state in item["replicas"].items())
            print(f"{item['file_id']}: {item['status']} ({states})")
        good = sum(1 for item in report if item["status"] in ("CONSISTENT", "RECOVERED"))
        print(f"Integrity check finished: {good}/{len(report)} file(s) consistent.")

    def _cmd_status(self, args):
        data = self.proxy.status()
        clients = data["clients"]
        print(f"Active clients: {len(clients)}/{self.proxy.max_clients}")
        if not clients:
            print("  (none)")
        for entry in clients:
            print(
                f"  client {entry['client_id']}: user={entry['username']} "
                f"pid={entry['pid']} login={entry['login_time']}"
            )
        print("Storage servers:")
        for server in data["servers"]:
            state = "available" if server["available"] else "unavailable"
            print(f"  {server['name']}: {state}, {server['files']} replica(s)")
        print("File distribution:")
        if not data["files"]:
            print("  (no files)")
        for item in data["files"]:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['file_id']}: {locations}")

    def _cmd_config(self, args):
        cfg = self.proxy.config()
        servers = cfg.get("storage_servers", [])
        print("System configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Maximum clients: {cfg.get('max_clients')}")
        print(f"  Cache capacity limit: {cfg.get('cache_size')} file(s)")
        print(f"  Operation timeout: {cfg.get('operation_timeout')} second(s)")
        print(f"  Maximum file size: {int(cfg.get('max_file_size', 0)) // 1024}KB")

    def _cmd_init(self, args):
        self.proxy.initialize()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up. User data removed; configuration preserved.")

    def _cmd_help(self, args):
        print(HELP_TEXT)


def main(argv=None):
    shell = Shell()
    shell.run(sys.stdin)
    return 0
