"""Command line interface reading commands from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write file content
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica consistency
  status                             Show clients, storage servers and distribution
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


class CLI:
    def __init__(self, proxy=None):
        self.proxy = proxy or Proxy()
        self.client = Client(self.proxy)
        self.commands = {
            "login": self._login,
            "logout": self._logout,
            "create": self._create,
            "read": self._read,
            "write": self._write,
            "delete": self._delete,
            "search": self._search,
            "ls": self._ls,
            "clear-cache": self._clear_cache,
            "integrity": self._integrity,
            "status": self._status,
            "config": self._config,
            "init": self._init,
            "cleanup": self._cleanup,
            "help": self._help,
            "exit": self._exit,
        }

    # ----- main loop ------------------------------------------------------
    def run(self, stream):
        interactive = bool(getattr(stream, "isatty", lambda: False)())
        try:
            while True:
                if interactive:
                    print("dfs> ", end="", flush=True)
                line = stream.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self.shutdown()
        return 0

    def shutdown(self):
        try:
            if self.client.logged_in:
                self.client.logout()
            else:
                self.client.clear_cache()
        except (FSError, OSError):
            pass

    def execute(self, line):
        """Run one command line. Returns False when the system should exit."""
        try:
            parts = shlex.split(line)
        except ValueError as exc:
            print("Invalid command syntax: %s" % exc)
            return True
        if not parts:
            return True
        name = parts[0].lower()
        args = parts[1:]
        handler = self.commands.get(name)
        if handler is None:
            print("Unknown command: %s (type 'help')" % name)
            return True
        try:
            result = handler(args)
        except FSError as exc:
            print(exc.message)
            return True
        except OSError as exc:
            print("System error: %s" % exc)
            return True
        return result is not False

    # ----- handlers -------------------------------------------------------
    def _login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return True
        if self.client.logged_in:
            print("Already logged in as %s. Please logout first." % self.client.username)
            return True
        self.client.login(args[0], args[1])
        print("Login successful. Welcome, %s!" % args[0])
        return True

    def _logout(self, args):
        if not self.client.logged_in:
            print("Not logged in.")
            return True
        self.client.logout()
        print("Logged out.")
        return True

    def _create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return True
        self.client.create_file(args[0], args[1])
        print("File created successfully.")
        return True

    def _read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return True
        content = self.client.read_file(args[0])
        print(content if content else "(empty file)")
        return True

    def _write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return True
        self.client.write_file(args[0], " ".join(args[1:]))
        print("File written successfully.")
        return True

    def _delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return True
        self.client.delete_file(args[0])
        print("File deleted successfully.")
        return True

    def _search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return True
        results = self.client.search_files(args[0])
        if not results:
            print("No files found.")
            return True
        for row in results:
            servers = ",".join(row["servers"]) or "-"
            owner = row["owner"] or "-"
            print("%s  owner=%s  servers=%s  cached=%s" % (
                row["file_name"], owner, servers, "yes" if row["cached"] else "no"))
        return True

    def _ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return True
        rows = self.client.list_files(args[0] if args else None)
        if not rows:
            print("No files found.")
            return True
        for row in rows:
            dist = " ".join("%s=%s" % (sid, state) for sid, state in sorted(row["distribution"].items()))
            print("%s  owner=%s  size=%d  permission=%s  %s" % (
                row["file_name"], row["owner"], row["size"], row["permission"], dist))
        return True

    def _clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")
        return True

    def _integrity(self, args):
        report = self.client.integrity()
        if not report:
            print("No files to check.")
            return True
        for row in report:
            replicas = ", ".join("%s=%s" % (sid, state) for sid, state in sorted(row["replicas"].items()))
            print("%s: %s [%s]" % (row["file_id"], row["consistency"], replicas))
        print("Integrity check completed.")
        return True

    def _status(self, args):
        status = self.client.status()
        print("Active clients:")
        active = status["active_clients"]
        if not active:
            print("  none")
        for rec in active:
            print("  %s  user=%s  pid=%s  login_time=%s" % (
                rec["client_id"], rec["username"], rec["pid"], rec["login_time"]))
        print("Storage servers:")
        for sid, state in sorted(status["storage_servers"].items()):
            print("  %s: %s" % (sid, state))
        print("File distribution:")
        for sid, files in sorted(status["file_distribution"].items()):
            print("  %s: %d file(s) %s" % (sid, len(files), ", ".join(files) or "-"))
        return True

    def _config(self, args):
        cfg = self.proxy.config()
        print("Storage server count: %s" % cfg["storage_server_count"])
        print("Maximum clients: %s" % cfg["max_clients"])
        print("Cache capacity limit: %s files" % cfg["cache_size"])
        print("Operation timeout: %s seconds" % cfg["operation_timeout"])
        return True

    def _init(self, args):
        self.proxy.initialize()
        print("System initialized.")
        return True

    def _cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up.")
        return True

    def _help(self, args):
        print(HELP_TEXT)
        return True

    def _exit(self, args):
        print("Exiting system.")
        return False


def run_cli(stream=None):
    cli = CLI()
    return cli.run(stream or sys.stdin)
