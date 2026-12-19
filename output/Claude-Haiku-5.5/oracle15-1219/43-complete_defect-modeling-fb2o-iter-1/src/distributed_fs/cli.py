"""Command line interface. Reads commands line by line from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: full | writable | readonly | private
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

USAGE = {
    "login": "Usage: login <username> <password>",
    "create": "Usage: create <filename> <permission>",
    "read": "Usage: read <filename>",
    "write": 'Usage: write <filename> "<content>"',
    "delete": "Usage: delete <filename>",
    "search": "Usage: search <keyword>",
    "ls": "Usage: ls [username]",
}


class ShellApp:
    def __init__(self):
        self.proxy = Proxy()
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
            "exit": self._cmd_exit,
        }

    # ------------------------------------------------------------ main loop

    def run(self, stream=None):
        source = stream if stream is not None else sys.stdin
        try:
            for raw_line in source:
                if not self.dispatch(raw_line):
                    break
        finally:
            self.shutdown()
        return 0

    def dispatch(self, line):
        """Execute one command line. Returns False when the program should exit."""
        line = line.strip()
        if not line:
            return True
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print("Error: invalid command syntax (%s)." % exc)
            return True
        command = tokens[0].lower()
        args = tokens[1:]
        handler = self._handlers.get(command)
        if handler is None:
            print("Unknown command: %s. Type 'help' for usage." % command)
            return True
        try:
            result = handler(args)
        except FSError as exc:
            print(exc.message)
            return True
        except (OSError, ValueError) as exc:
            print("Error: %s" % exc)
            return True
        return result is not False

    def shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.session_id = None
            self.client.username = None

    # ---------------------------------------------------------------- helpers

    def _need_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")
        return self.client.session_id

    @staticmethod
    def _expect(args, count, command):
        if len(args) != count:
            raise FSError(USAGE[command])

    # --------------------------------------------------------------- commands

    def _cmd_login(self, args):
        self._expect(args, 2, "login")
        if self.client.session_id:
            raise FSError("Already logged in as %s. Please logout first." % self.client.username)
        info = self.proxy.login(args[0], args[1])
        self.client.session_id = info["session_id"]
        self.client.username = info["username"]
        print("Login successful. Welcome, %s (%s)." % (info["username"], info["client_id"]))

    def _cmd_logout(self, args):
        session_id = self._need_login()
        self.proxy.logout(session_id)
        self.client.session_id = None
        self.client.username = None
        print("Logged out.")

    def _cmd_create(self, args):
        self._expect(args, 2, "create")
        session_id = self._need_login()
        self.proxy.create_file(session_id, args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, args):
        self._expect(args, 1, "read")
        session_id = self._need_login()
        self.proxy.authorize(session_id, args[0], "read")
        content = self.client.read_file(args[0])
        print(content)

    def _cmd_write(self, args):
        if len(args) < 2:
            raise FSError(USAGE["write"])
        self._need_login()
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        self._expect(args, 1, "delete")
        self._need_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        self._expect(args, 1, "search")
        session_id = self._need_login()
        keyword = args[0]
        results = self.proxy.search_files(session_id, keyword)
        cached = self.client.search_cache(keyword)
        if not results and not cached:
            print("No matching files found.")
            return
        for name in cached:
            print("cache: %s (local client cache)" % name)
        for row in results:
            locations = ", ".join(row["locations"]) or "no replicas"
            print("%s owner=%s permission=%s locations=[%s]"
                  % (row["name"], row["owner"], row["permission"], locations))

    def _cmd_ls(self, args):
        if len(args) > 1:
            raise FSError(USAGE["ls"])
        owner = args[0] if args else self.client.username
        if owner is None:
            raise FSError("Please login first or specify a username: ls <username>")
        rows = self.proxy.list_files(owner)
        if not rows:
            print("No files for %s." % owner)
            return
        for row in rows:
            distribution = " ".join("%s=%s" % (server, state)
                                    for server, state in row["distribution"].items())
            print("%s  permission=%s  size=%d  distribution: %s"
                  % (row["name"], row["permission"], row["size"], distribution))

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        reports = self.proxy.integrity_check()
        if not reports:
            print("No files to check.")
            return
        for report in reports:
            replicas = " ".join("%s=%s" % (server, state)
                                for server, state in report["replicas"].items())
            line = "%s: %s replicas[%s]" % (report["file_id"], report["status"], replicas)
            if report["repaired"]:
                line += " repaired[%s]" % ",".join(report["repaired"])
            print(line)

    def _cmd_status(self, args):
        info = self.proxy.status()
        print("Active clients:")
        if not info["active_clients"]:
            print("  none")
        for client in info["active_clients"]:
            print("  %s user=%s pid=%s login=%s"
                  % (client["client_id"], client["username"], client["pid"], client["login_time"]))
        print("Storage servers:")
        for name, state in info["storage_servers"].items():
            print("  %s: %s" % (name, state))
        print("Files: %d" % info["file_count"])
        print("File distribution (replicas per server):")
        for name, count in info["file_distribution"].items():
            print("  %s: %d" % (name, count))

    def _cmd_config(self, args):
        config = self.proxy.get_config()
        print("Storage server count: %d" % config["storage_server_count"])
        print("Maximum client count: %d" % config["max_clients"])
        print("Cache capacity limit: %d files" % config["cache_capacity"])
        print("Operation timeout: %d seconds" % config["operation_timeout"])
        print("Maximum file size: %d KB" % config["max_file_size_kb"])

    def _cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.client.clear_cache()
        self.proxy.cleanup()
        print("System data cleaned up.")

    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_exit(self, args):
        print("Goodbye.")
        return False
