"""Command-line interface. Commands are read line by line from stdin."""
import shlex
import sys

from .client import Client
from .errors import FSError
from .proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        log in as a user
  logout                             log out the current user
  create <filename> <permission>     permission: writable | readonly | private | shared
  read <filename>                    read a file
  write <filename> "<content>"       write text content to a file
  delete <filename>                  delete a file
  search <keyword>                   search files by name
  ls [username]                      list files and their distribution
  clear-cache                        clear the local cache
  integrity                          check replica integrity of all files
  status                             show sessions, storage servers and distribution
  config                             show system configuration
  init                               initialize directory structure
  cleanup                            delete all user data (keeps config/)
  help                               show this help
  exit                               log out and exit"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = None
        self._handlers = {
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
        }

    # ------------------------------------------------------------ dispatch
    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        if command == "exit":
            return False
        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return True
        handler(args)
        return True

    def run(self):
        print("Distributed File System ready. Type 'help' for commands.")
        try:
            while True:
                line = sys.stdin.readline()
                if line == "":
                    break
                try:
                    keep_running = self.execute(line)
                except FSError as exc:
                    print(exc)
                    keep_running = True
                except Exception as exc:  # keep the shell alive on unexpected errors
                    print(f"Error: {exc}")
                    keep_running = True
                if not keep_running:
                    break
        except KeyboardInterrupt:
            print()
        finally:
            if self.client is not None:
                self.client.logout()
                self.client = None

    def _require_login(self):
        if self.client is None or not self.client.session_id:
            print("Please login first. Usage: login <username> <password>")
            return None
        return self.client

    # ------------------------------------------------------------ handlers
    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client is not None and self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        client = Client(self.proxy)
        try:
            client.login(args[0], args[1])
        except FSError as exc:
            print(exc)
            return
        self.client = client
        print("Login successful.")

    def _cmd_logout(self, args):
        client = self._require_login()
        if client is None:
            return
        client.logout()
        self.client = None
        print("Logged out.")

    def _cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        client = self._require_login()
        if client is None:
            return
        client.create_file(args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        client = self._require_login()
        if client is None:
            return
        content = client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def _cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        client = self._require_login()
        if client is None:
            return
        content = " ".join(args[1:])
        client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        client = self._require_login()
        if client is None:
            return
        client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        client = self._require_login()
        if client is None:
            return
        results = client.search_files(args[0])
        if not results:
            print("No matching files found.")
            return
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            cached = "yes" if item["cached"] else "no"
            print(f"{item['name']} | owner={item['owner']} | permission={item['level']} "
                  f"| locations={locations} | cached={cached}")

    def _cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        client = self._require_login()
        if client is None:
            return
        listing = client.list_files(args[0] if args else None)
        if not listing:
            print("No files found.")
            return
        for item in listing:
            replicas = " ".join(f"{s}:{'yes' if ok else 'no'}"
                                for s, ok in item["replicas"].items())
            print(f"{item['name']} | owner={item['owner']} | permission={item['level']} "
                  f"| size={item['size']} bytes | replicas: {replicas}")

    def _cmd_clear_cache(self, args):
        client = self._require_login()
        if client is None:
            return
        print(client.clear_cache())

    def _cmd_integrity(self, args):
        client = self._require_login()
        if client is None:
            return
        report = client.integrity_check()
        if not report:
            print("No files found.")
            return
        for item in report:
            print(f"{item['name']} (owner={item['owner']}): {item['status']}")
            for server, state in item["replicas"].items():
                print(f"    {server}: {state}")

    def _cmd_status(self, args):
        status = self.proxy.status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage Servers:")
        for server, health in status["servers"].items():
            print(f"  {server}: {health}")
        print(f"File Distribution (total files: {status['file_count']}):")
        for server, count in status["file_distribution"].items():
            print(f"  {server}: {count} replica(s)")

    def _cmd_config(self, args):
        cfg = self.proxy.config_summary()
        print(f"Storage server count: {cfg['storage_server_count']}")
        print(f"Maximum client count: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']}")
        print(f"Operation timeout threshold: {cfg['operation_timeout']} seconds")

    def _cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        if self.client is not None:
            self.client.logout()
            self.client = None
        self.proxy.cleanup_system()
        print("System cleaned up.")


def main():
    Shell().run()
