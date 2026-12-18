"""Interactive command-line shell: reads commands line by line from stdin."""

import re
import sys

from distributed_fs.client import Client
from distributed_fs.config import DEFAULT_PERMISSION
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

WRITE_PATTERN = re.compile(r'^\s*(\S+)\s+"(.*)"\s*$', re.DOTALL)

HELP_TEXT = """Commands:
  login <username> <password>        log in to the system
  logout                             log out of the current session
  create <filename> <permission>     create a file (full|writable|readonly|private)
  read <filename>                    read a file (local cache is checked first)
  write <filename> "<content>"       write text content to a file
  delete <filename>                  delete a file
  search <keyword>                   search local cache and all storage servers
  ls [username]                      list a user's files and their distribution
  clear-cache                        clear the local cache
  integrity                          check data integrity and repair replicas
  status                             show clients, storage servers and file distribution
  config                             show system configuration
  init                               create the system directory structure
  cleanup                            delete user data (config/ is preserved)
  help                               show this help
  logout / exit                      log out / exit the system"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self._commands = {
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

    @property
    def logged_in(self):
        return self.client.session_id is not None

    def _require_login(self):
        if not self.logged_in:
            raise FSError("Please login first.")

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            return True
        parts = stripped.split(None, 1)
        command = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        if command in ("exit", "quit"):
            self.close()
            print("Goodbye.")
            return False
        handler = self._commands.get(command)
        if handler is None:
            print("Unknown command: %s. Type 'help' for usage." % command)
            return True
        try:
            handler(rest)
        except FSError as exc:
            print(exc.message)
        except OSError as exc:
            print("System error: %s" % exc)
        return True

    def close(self):
        if self.logged_in:
            try:
                self.proxy.logout(self.client.session_id)
            except OSError:
                pass
            self.client.detach()

    # ----- handlers -----
    def _cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.logged_in:
            print("Already logged in as %s. Please logout first." % self.client.username)
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        session = self.proxy.get_session(session_id) or {}
        client_id = session.get("client_id")
        self.client.attach(session_id, username, client_id)
        print("Login successful. Welcome, %s! (%s)" % (username, client_id))

    def _cmd_logout(self, rest):
        if not self.logged_in:
            print("Not logged in.")
            return
        self.proxy.logout(self.client.session_id)
        self.client.detach()
        print("Logged out.")

    def _cmd_create(self, rest):
        args = rest.split()
        if not 1 <= len(args) <= 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        permission = args[1] if len(args) == 2 else DEFAULT_PERMISSION
        self.client.create_file(args[0], permission)
        print("File created successfully.")

    def _cmd_read(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        print(self.client.read_file(args[0]))

    def _cmd_write(self, rest):
        self._require_login()
        match = WRITE_PATTERN.match(rest)
        if match:
            name, raw = match.group(1), match.group(2)
        else:
            parts = rest.strip().split(None, 1)
            if len(parts) < 2:
                print('Usage: write <filename> "<content>"')
                return
            name, raw = parts[0], parts[1]
            if len(raw) >= 2 and raw[0] == raw[-1] == '"':
                raw = raw[1:-1]
        content = raw.replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t")
        self.client.write_file(name, content)
        print("File written successfully.")

    def _cmd_delete(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        cache_matches, server_matches = self.client.search(args[0])
        if not cache_matches and not server_matches:
            print("No files found.")
            return
        for name in cache_matches:
            print("[cache] %s" % name)
        for item in server_matches:
            access = "accessible" if item["accessible"] else "no access"
            print("[storage] %s/%s on %s (permission=%s, %s)" % (
                item["owner"], item["name"], ",".join(item["locations"]),
                item["permission"], access))

    def _cmd_ls(self, rest):
        args = rest.split()
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        rows = self.client.list_files(args[0] if args else None)
        if not rows:
            print("No files found.")
            return
        for row in rows:
            replicas = ", ".join("%s=%s" % (sid, status) for sid, status in sorted(row["replicas"].items()))
            print("%-20s owner=%s permission=%-9s size=%d replicas: %s" % (
                row["name"], row["owner"], row["permission"], row["size"], replicas))

    def _cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, rest):
        report = self.proxy.integrity()
        for sid, health in sorted(report["servers"].items()):
            print("Storage server %s: %s" % (sid, health))
        files = report["files"]
        if not files:
            print("No files to check.")
            return
        consistent = 0
        for item in files:
            replicas = ", ".join("%s=%s" % (sid, status) for sid, status in sorted(item["replicas"].items()))
            print("%s/%s: %s -> %s" % (item["owner"], item["name"], replicas, item["status"]))
            if item["repaired"]:
                print("  recovered replicas on: %s" % ", ".join(item["repaired"]))
            if item["status"] == "CONSISTENT":
                consistent += 1
        print("Integrity check complete: %d/%d file(s) consistent." % (consistent, len(files)))

    def _cmd_status(self, rest):
        info = self.proxy.status()
        print("Active clients: %d/%d" % (len(info["active_clients"]), info["max_clients"]))
        for client in info["active_clients"]:
            print("  %s: user=%s pid=%s since %s" % (
                client["client_id"], client["username"], client["pid"], client["login_time"]))
        print("Storage servers:")
        for server in info["servers"]:
            print("  %s: %s (%s, last check %s)" % (
                server["server_id"], server["health"], server["path"], server["last_check"]))
        print("File distribution:")
        if not info["files"]:
            print("  No files.")
        for item in info["files"]:
            replicas = ", ".join("%s=%s" % (sid, status) for sid, status in sorted(item["replicas"].items()))
            print("  %s/%s: %s" % (item["owner"], item["name"], replicas))

    def _cmd_config(self, rest):
        cfg = self.proxy.config()
        print("Storage server count: %d" % cfg["storage_server_count"])
        print("Maximum client count: %d" % cfg["max_clients"])
        print("Cache capacity limit: %d files" % cfg["cache_capacity_limit"])
        print("Operation timeout: %d seconds" % cfg["operation_timeout"])
        print("Maximum file size: %d KB" % cfg["max_file_size_kb"])

    def _cmd_init(self, rest):
        self.proxy.init_system()
        print("System initialized.")

    def _cmd_cleanup(self, rest):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up. Configuration files were preserved.")

    def _cmd_help(self, rest):
        print(HELP_TEXT)


def run(stream=None):
    """Read commands line by line until exit or end of input."""
    stream = stream or sys.stdin
    shell = Shell()
    interactive = hasattr(stream, "isatty") and stream.isatty()
    try:
        while True:
            if interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = stream.readline()
            if not line:
                break
            if not shell.execute(line):
                break
    except KeyboardInterrupt:
        return 130
    finally:
        shell.close()
    return 0
