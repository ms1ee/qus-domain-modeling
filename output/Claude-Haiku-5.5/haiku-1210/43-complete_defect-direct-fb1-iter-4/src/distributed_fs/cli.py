"""Command-line interface: reads commands line by line from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.permissions import PERMISSION_LEVELS
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity and recover copies
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize directory structure
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Exit the system"""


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

    def run(self, stream=None):
        stream = stream if stream is not None else sys.stdin
        interactive = hasattr(stream, "isatty") and stream.isatty()
        try:
            while True:
                if interactive:
                    sys.stdout.write("> ")
                    sys.stdout.flush()
                line = stream.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                if self._dispatch(line) is False:
                    break
        finally:
            self._shutdown()
        return 0

    def _shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass

    def _dispatch(self, line):
        """Execute one command. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: unbalanced quotes in command.")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        if command in ("exit", "quit"):
            return False
        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(exc)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    # ------------------------------------------------------------ handlers
    def _cmd_login(self, args):
        if len(args) != 2:
            raise FSError("Usage: login <username> <password>")
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}.")

    def _cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def _cmd_create(self, args):
        if len(args) not in (1, 2):
            raise FSError("Usage: create <filename> <permission>")
        permission = args[1] if len(args) == 2 else "private"
        self.client.create_file(args[0], permission)
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            raise FSError("Usage: read <filename>")
        content = self.client.read_file(args[0])
        print(content)

    def _cmd_write(self, args):
        if len(args) < 2:
            raise FSError('Usage: write <filename> "<content>"')
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            raise FSError("Usage: delete <filename>")
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            raise FSError("Usage: search <keyword>")
        results = self.client.search(args[0])
        if not results:
            print("No matching files found.")
            return
        for item in results:
            locations = ",".join(item["locations"]) or "none"
            print(
                f"{item['name']}  owner={item['owner'] or '-'}  locations={locations}  "
                f"cached={'yes' if item['cached'] else 'no'}  "
                f"readable={'yes' if item['readable'] else 'no'}"
            )

    def _cmd_ls(self, args):
        if len(args) > 1:
            raise FSError("Usage: ls [username]")
        entries = self.client.list_files(args[0] if args else None)
        if not entries:
            print("No files found.")
            return
        for entry in entries:
            locations = ",".join(entry["locations"]) or "none"
            print(
                f"{entry['name']}  owner={entry['owner']}  permission={entry['permission']}  "
                f"size={entry['size']}B  replicas={locations}  distribution={entry['distribution']}"
            )

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        results = self.proxy.integrity()
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = " ".join(f"{server}={state}" for server, state in item["replicas"].items())
            print(f"{item['file_id']}: {item['status']} | {replicas}")

    def _cmd_status(self, args):
        info = self.proxy.status()
        print(f"Active clients: {len(info['active_clients'])}/{info['max_clients']}")
        for client in info["active_clients"]:
            print(f"  client={client['client_id']} user={client['username']} pid={client['pid']}")
        print("Storage servers:")
        for server, state in info["servers"].items():
            label = "available" if state["available"] else "unavailable"
            print(f"  {server}: {label} ({state['path']})")
        print("File distribution:")
        if not info["files"]:
            print("  (no files)")
        for item in info["files"]:
            locations = ",".join(item["locations"]) or "none"
            print(f"  {item['file_id']} -> {locations}")

    def _cmd_config(self, args):
        config = self.proxy.config()
        servers = config.get("storage_servers", [])
        print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {config.get('max_clients')}")
        print(f"Cache capacity limit: {config.get('cache_size')} files")
        print(f"Operation timeout: {config.get('operation_timeout')} seconds")
        print(f"Maximum file size: {config.get('max_file_size')} bytes")

    def _cmd_init(self, args):
        self.proxy.init()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        print("System cleaned up. User data removed; configuration preserved.")

    def _cmd_help(self, args):
        print(HELP_TEXT)


def main(argv=None):
    shell = Shell()
    return shell.run()
