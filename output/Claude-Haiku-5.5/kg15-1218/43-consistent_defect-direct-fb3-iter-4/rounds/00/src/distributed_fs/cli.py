"""Command-line interface: reads commands line by line from stdin."""

import shlex
import sys

from .client import Client
from .errors import FSError
from .proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <writable|readonly|private|shared>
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


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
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

    # ----- dispatch ------------------------------------------------------

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Not logged in. Please login first.")

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Invalid command syntax. Check quotes.")
            return True
        if not parts:
            return True
        command, args = parts[0].lower(), parts[1:]
        if command == "exit":
            self.client.close()
            print("Goodbye.")
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            handler(args)
        except FSError as error:
            print(error.message)
        except OSError as error:
            print(f"System error: {error}")
        return True

    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        try:
            while True:
                if interactive:
                    print("dfs> ", end="", flush=True)
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self.client.close()

    # ----- commands ------------------------------------------------------

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, args):
        self._require_login()
        self.client.logout()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        self.proxy.create_file(self.client.session_id, args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        file_name = args[0]
        content = " ".join(args[1:])
        self.proxy.write_file(self.client.session_id, file_name, content)
        self.client.update_cache(file_name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.proxy.delete_file(self.client.session_id, args[0])
        self.client.forget(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) < 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        keyword = " ".join(args)
        cached = self.client.search_cache(keyword)
        storage_matches = self.proxy.search_files(self.client.session_id, keyword)
        if not cached and not storage_matches:
            print("No matching files found.")
            return
        if cached:
            print("Local cache:")
            for name in cached:
                print(f"  {name}")
        if storage_matches:
            print("Storage servers:")
            for match in storage_matches:
                print(f"  {match['file_id']} -> {', '.join(match['locations'])}")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        owner = args[0] if args else None
        entries = self.proxy.list_files(self.client.session_id, owner)
        if not entries:
            print("No files found.")
            return
        print(f"Files owned by {owner or self.client.username}:")
        for entry in entries:
            replicas = ",".join(entry["replicas"]) or "none"
            print(f"  {entry['name']:<20} permission={entry['permission']:<9} "
                  f"size={entry['size']}B replicas={replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        self._require_login()
        lines = self.proxy.integrity_check(self.client.session_id)
        if not lines:
            print("No files to check.")
            return
        for line in lines:
            print(line)
        print("Integrity check completed.")

    def cmd_status(self, args):
        status = self.proxy.system_status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage servers:")
        for server, state in status["storage"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        if not status["distribution"]:
            print("  (no files)")
        for file_id, locations in status["distribution"].items():
            print(f"  {file_id}: {', '.join(locations) or 'none'}")

    def cmd_config(self, args):
        info = self.proxy.config_info()
        print("System configuration:")
        print(f"  Storage servers: {info['storage_servers']}")
        print(f"  Maximum clients: {info['max_clients']}")
        print(f"  Cache capacity: {info['cache_size']} files")
        print(f"  Operation timeout: {info['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0
