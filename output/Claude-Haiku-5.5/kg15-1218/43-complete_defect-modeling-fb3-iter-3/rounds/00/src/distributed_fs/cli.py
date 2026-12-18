"""Command line interface reading commands from standard input."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

PROMPT = "dfs> "

HELP_TEXT = """Commands:
  login <username> <password>      Log in to the system
  logout                           Log out the current user
  create <filename> <permission>   Create a file (full|writable|readonly|private)
  read <filename>                  Read a file
  write <filename> "<content>"     Write text content to a file
  delete <filename>                Delete a file
  search <keyword>                 Search files by keyword
  ls [username]                    List files of a user (default: current user)
  clear-cache                      Clear the local cache
  integrity                        Check replica integrity of all files
  status                           Show clients, storage servers and file distribution
  config                           Show system configuration
  init                             Initialize system directories
  cleanup                          Delete all user data (config/ is kept)
  help                             Show this help
  exit                             Exit the system"""


def _is_interactive(stream):
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):
        return False


class CommandLineInterface:
    """Parses and executes commands line by line."""

    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.running = True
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
            "exit": self._cmd_exit,
            "quit": self._cmd_exit,
        }

    @property
    def session_id(self):
        return self.client.session_id

    @property
    def username(self):
        return self.client.username

    def run(self, stream):
        interactive = _is_interactive(stream)
        while self.running:
            if interactive:
                sys.stdout.write(PROMPT)
                sys.stdout.flush()
            line = stream.readline()
            if line == "":
                break
            line = line.strip()
            if line:
                self.execute(line)
        self.shutdown()

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print("Invalid command syntax: %s" % exc)
            return
        if not tokens:
            return
        handler = self.commands.get(tokens[0].lower())
        if handler is None:
            print("Unknown command: %s. Type 'help' for usage." % tokens[0])
            return
        try:
            handler(tokens[1:])
        except FSError as exc:
            print(exc)
        except Exception as exc:  # keep the shell alive on unexpected errors
            print("Error: %s" % exc)

    def shutdown(self):
        self._logout_quietly()
        self.client.close()

    def _require_login(self):
        if not self.session_id:
            raise FSError("Please login first.")

    def _logout_quietly(self):
        if self.session_id:
            try:
                self.proxy.logout(self.session_id)
            except FSError:
                pass
        self.client.set_session(None, None)

    # ----- handlers ---------------------------------------------------------

    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        username, password = args
        if self.session_id:
            self._logout_quietly()
        session_id = self.proxy.login(username, password)
        self.client.set_session(session_id, username)
        print("Login successful. Welcome, %s." % username)

    def _cmd_logout(self, args):
        if not self.session_id:
            print("Not logged in.")
            return
        self.proxy.logout(self.session_id)
        self.client.set_session(None, None)
        print("Logged out.")

    def _cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        name, permission = args
        self.proxy.create_file(self.session_id, name, permission)
        self.client.invalidate(name)
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        name = args[0]
        self.proxy.authorize_read(self.session_id, name)
        content = self.client.read_file(name)
        print(content)

    def _cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        name = args[0]
        content = " ".join(args[1:])
        owner = self.proxy.write_file(self.session_id, name, content)
        if owner == self.username:
            self.client.update_cache(name, content)
        else:
            self.client.invalidate(name)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        name = args[0]
        self.proxy.delete_file(self.session_id, name)
        self.client.invalidate(name)
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        keyword = args[0]
        results = self.proxy.search_files(self.session_id, keyword)
        names = set()
        if not results:
            print("No matching files on storage servers.")
        for item in results:
            names.add(item["name"])
            print("  %s  owner=%s  permission=%s  servers=%s" % (
                item["name"], item["owner"], item["permission"],
                ",".join(item["servers"]) or "none"))
        for cached in self.client.cached_names():
            if keyword.lower() in cached.lower() and cached not in names:
                print("  %s  location=client cache" % cached)

    def _cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        target = args[0] if args else self.username
        files = self.proxy.list_files(self.session_id, target)
        if not files:
            print("No files found for user %s." % target)
            return
        print("Files of %s:" % target)
        for item in files:
            print("  %s  permission=%s  size=%d  servers=%s" % (
                item["name"], item["permission"], item["size"],
                ",".join(item["servers"]) or "none"))

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for item in results:
            print("%s: %s" % (item["file_id"], item["status"]))
            for server, state in sorted(item["replicas"].items()):
                print("  %s: %s" % (server, state))
        print("Integrity check completed for %d file(s)." % len(results))

    def _cmd_status(self, args):
        info = self.proxy.status()
        print("Active clients: %d" % len(info["active_clients"]))
        for item in info["active_clients"]:
            print("  %s user=%s login_time=%s" % (
                item["client_id"], item["username"], item["login_time"]))
        print("Storage servers:")
        for server, state in sorted(info["storage_servers"].items()):
            print("  %s: %s" % (server, state))
        print("File distribution:")
        if not info["file_distribution"]:
            print("  (no files)")
        for item in info["file_distribution"]:
            print("  %s: %s" % (item["file_id"], ", ".join(item["servers"]) or "none"))

    def _cmd_config(self, args):
        cfg = self.proxy.config_summary()
        print("Storage servers: %d" % cfg["storage_servers"])
        print("Maximum clients: %d" % cfg["max_clients"])
        print("Cache capacity limit: %d files" % cfg["cache_capacity"])
        print("Operation timeout: %d seconds" % cfg["operation_timeout"])

    def _cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self._logout_quietly()
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_exit(self, args):
        print("Goodbye.")
        self.running = False


def main(argv=None):
    cli = CommandLineInterface()
    try:
        cli.run(sys.stdin)
    except KeyboardInterrupt:
        cli.shutdown()
    return 0
