"""Command-line interface: reads commands from stdin and prints results."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.common import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  init                              Initialize system directories and config
  login <username> <password>       Log in
  logout                            Log out
  create <filename> <permission>    Create file (full|writable|readonly|private)
  read <filename>                   Read file content
  write <filename> "<content>"      Write file content
  delete <filename>                 Delete file
  search <keyword>                  Search local cache and storage servers
  ls [username]                     List files of a user (default: current user)
  clear-cache                       Clear local cache
  integrity                         Check data integrity of all files
  status                            Show system status
  config                            Show system configuration
  cleanup                           Delete all user data (keeps config/)
  logout                            Log out
  exit                              Exit the system"""


class Shell:
    def __init__(self, proxy=None, stdin=None, stdout=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.stdin = stdin if stdin is not None else sys.stdin
        self.stdout = stdout if stdout is not None else sys.stdout
        self.commands = {
            "help": self.cmd_help,
            "init": self.cmd_init,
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
            "cleanup": self.cmd_cleanup,
            "exit": self.cmd_exit,
        }

    # ---------------------------------------------------------------- utility
    def _print(self, text=""):
        print(text, file=self.stdout, flush=True)

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")

    def run(self):
        try:
            for raw in self.stdin:
                line = raw.strip()
                if not line:
                    continue
                if self.execute(line) is False:
                    break
        finally:
            if self.client.session_id:
                self.client.logout()

    def execute(self, line):
        try:
            parts = shlex.split(line)
        except ValueError:
            self._print("Invalid command syntax.")
            return True
        if not parts:
            return True
        command, args = parts[0].lower(), parts[1:]
        handler = self.commands.get(command)
        if handler is None:
            self._print("Unknown command: {}. Type 'help' for usage.".format(command))
            return True
        try:
            result = handler(args)
        except FSError as exc:
            self._print(exc.message)
            return True
        except Exception as exc:  # keep the interactive loop alive
            self._print("Error: {}".format(exc))
            return True
        return result is not False

    # --------------------------------------------------------------- commands
    def cmd_help(self, args):
        self._print(HELP_TEXT)

    def cmd_init(self, args):
        self.proxy.initialize()
        self._print("System initialized.")

    def cmd_login(self, args):
        if len(args) != 2:
            raise FSError("Usage: login <username> <password>")
        if self.client.session_id:
            self.client.logout()
        self.client.login(args[0], args[1])
        self._print("Login successful.")

    def cmd_logout(self, args):
        self._require_login()
        self.client.logout()
        self._print("Logout successful.")

    def cmd_create(self, args):
        if len(args) != 2:
            raise FSError("Usage: create <filename> <permission>")
        self._require_login()
        self.client.create_file(args[0], args[1])
        self._print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            raise FSError("Usage: read <filename>")
        self._require_login()
        content = self.client.read_file(args[0])
        self._print("--- Content of {} ---".format(args[0]))
        self._print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            raise FSError('Usage: write <filename> "<content>"')
        self._require_login()
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        self._print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            raise FSError("Usage: delete <filename>")
        self._require_login()
        self.client.delete_file(args[0])
        self._print("File deleted successfully.")

    def cmd_search(self, args):
        if not args:
            raise FSError("Usage: search <keyword>")
        self._require_login()
        keyword = " ".join(args)
        result = self.client.search(keyword)
        if not result["cached"] and not result["remote"]:
            self._print("No matching files found.")
            return
        self._print("Search results for '{}':".format(keyword))
        for name in result["cached"]:
            self._print("  {} [local cache]".format(name))
        for item in result["remote"]:
            locations = ", ".join(item["locations"]) or "NONE"
            self._print("  {} (owner: {}) locations: {}".format(item["name"], item["owner"], locations))

    def cmd_ls(self, args):
        if len(args) > 1:
            raise FSError("Usage: ls [username]")
        self._require_login()
        owner = args[0] if args else None
        files = self.client.list_files(owner)
        label = owner or self.client.username
        if not files:
            self._print("No files found for {}.".format(label))
            return
        self._print("Files of {}:".format(label))
        total = self.proxy.config.get("storage_servers") and len(self.proxy.system_config["storage_servers"])
        for item in files:
            locations = ", ".join(item["locations"]) or "NONE"
            self._print("  {}  permission={}  size={}  locations: {} ({}/{} replicas)".format(
                item["name"], item["permission"], item["size"], locations,
                len(item["locations"]), len(item["replicas"]) or total))

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        self._print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            self._print("No files to check.")
            return
        for item in results:
            replicas = ", ".join("{}={}".format(s, st) for s, st in item["statuses"].items())
            verdict = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            line = "  {}: {} | replicas: {}".format(item["file"], verdict, replicas)
            if item["recovered"]:
                line += " | recovered: " + ", ".join(item["recovered"])
            self._print(line)
        self._print("Integrity check finished: {} file(s) checked.".format(len(results)))

    def cmd_status(self, args):
        status = self.proxy.system_status()
        self._print("Active Sessions: {} / {}".format(status["active_sessions"], status["max_clients"]))
        self._print("Storage Servers:")
        for name, state in status["servers"].items():
            self._print("  {}: {}".format(name, state))
        self._print("File Distribution:")
        if not status["files"]:
            self._print("  (no files)")
        for item in status["files"]:
            locations = ", ".join(item["locations"]) or "NONE"
            self._print("  {} (owner: {}, permission: {}): {} [{}/{} replicas]".format(
                item["file"], item["owner"], item["permission"], locations,
                len(item["locations"]), len(item["replicas"])))

    def cmd_config(self, args):
        cfg = self.proxy.get_config()
        self._print("Storage servers: {}".format(cfg["storage_servers"]))
        self._print("Maximum clients: {}".format(cfg["max_clients"]))
        self._print("Cache capacity: {} files".format(cfg["cache_size"]))
        self._print("Operation timeout: {} seconds".format(cfg["operation_timeout"]))

    def cmd_cleanup(self, args):
        if self.client.session_id:
            self.client.logout()
        self.proxy.cleanup()
        self._print("System cleaned up.")

    def cmd_exit(self, args):
        if self.client.session_id:
            self.client.logout()
        self._print("Goodbye.")
        return False
