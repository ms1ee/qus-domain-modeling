"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs import config  # noqa: E402
from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out the current user
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file (owner only)
  search <keyword>                   Search cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica consistency
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize the directory structure
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Log out and exit"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.commands = {
            "help": self.cmd_help,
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
        }

    # ----------------------------------------------------------------- commands
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print("Already logged in as {}. Please logout first.".format(self.client.username))
            return
        session_id = self.proxy.login(args[0], args[1])
        self.client.attach(session_id, args[0])
        print("Login successful. Welcome, {}!".format(args[0]))

    def cmd_logout(self, args):
        if not self.client.session_id:
            raise FSError("Not logged in. Please login first.")
        self.proxy.logout(self.client.session_id)
        self.client.detach()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        print(self.client.read_file(args[0]))

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self.client.write_file(args[0], " ".join(args[1:]))
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        cached, servers = self.client.search(args[0])
        if not cached and not servers:
            print("No files found.")
            return
        if cached:
            print("Local cache:")
            for name in cached:
                print("  {}".format(name))
        if servers:
            print("Storage servers:")
            for entry in servers:
                print("  {}  owner={} permission={} replicas={}".format(
                    entry["file_id"], entry["owner"], entry["permission"],
                    self._format_replicas(entry["replicas"])))

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        owner = args[0] if args else None
        entries = self.client.list_files(owner)
        if not entries:
            print("No files found.")
            return
        for entry in entries:
            print("{}  owner={} permission={} size={} replicas={}".format(
                entry["name"], entry["owner"], entry["permission"], entry["size"],
                self._format_replicas(entry["replicas"])))

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        reports = self.proxy.integrity_check()
        if not reports:
            print("No files to check.")
            return
        consistent_count = 0
        for report in reports:
            state = "CONSISTENT" if report["consistent"] else "INCONSISTENT"
            if report["consistent"]:
                consistent_count += 1
            line = "{}: {} replicas={}".format(
                report["file_id"], state, self._format_replicas(report["replicas"]))
            if report["recovered"]:
                line += " recovered={}".format(",".join(report["recovered"]))
            print(line)
        print("Summary: {}/{} files consistent.".format(consistent_count, len(reports)))

    def cmd_status(self, args):
        status = self.proxy.system_status()
        print("Active clients ({}/{}):".format(len(status["active_clients"]),
                                              status["max_clients"]))
        for session in status["active_clients"]:
            print("  {} user={} pid={}".format(session["client_id"],
                                             session["username"], session["pid"]))
        print("Storage servers:")
        for server, state in status["servers"].items():
            print("  {}: {}".format(server, state))
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for file_id, replicas in status["files"].items():
            print("  {}: {}".format(file_id, self._format_replicas(replicas)))

    def cmd_config(self, args):
        info = self.proxy.config_info()
        print("Storage servers: {}".format(info["storage_servers"]))
        print("Max clients: {}".format(info["max_clients"]))
        print("Cache capacity (files): {}".format(info["cache_size"]))
        print("Operation timeout (s): {}".format(info["operation_timeout"]))
        print("Max file size (bytes): {}".format(info["max_file_size"]))

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.client.clear_cache()
        self.proxy.cleanup_system()
        print("System cleaned up. User data removed; configuration preserved.")

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _format_replicas(replicas):
        return ",".join("{}:{}".format(server, state) for server, state in replicas.items())

    def dispatch(self, tokens):
        command = tokens[0].lower()
        handler = self.commands.get(command)
        if handler is None:
            print("Unknown command: {}. Type 'help' for the command list.".format(command))
            return
        handler(tokens[1:])

    def _shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.detach()
        print("Goodbye.")

    def run(self, stream):
        print("Distributed file system ready. Type 'help' for commands.")
        for raw in stream:
            line = raw.strip()
            if not line:
                continue
            try:
                tokens = shlex.split(line)
            except ValueError:
                print("Error: unmatched quotation in command.")
                continue
            if not tokens:
                continue
            if tokens[0].lower() == "exit":
                break
            try:
                self.dispatch(tokens)
            except FSError as exc:
                print(exc)
            except OSError as exc:
                print("Error: {}".format(exc))
        self._shutdown()


def main():
    try:
        shell = Shell()
    except OSError as exc:
        print("Error: cannot initialize system: {}".format(exc))
        return 1
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        shell._shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
