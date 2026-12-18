"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
"""
import os
import shlex
import shutil
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs import config_store  # noqa: E402
from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.paths import (  # noqa: E402
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    ensure_layout,
)
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file (local cache first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers by file name
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica consistency
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Create the system directory structure
  cleanup                            Delete user data (configuration is kept)
  help                               Show this help
  exit                               Exit the system"""


class Shell:
    """Reads commands line by line and dispatches them."""

    def __init__(self):
        ensure_layout()
        config_store.ensure_config()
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
            "exit": self.cmd_exit,
        }

    # ----------------------------------------------------------------- loop
    def run(self):
        print("Simplified Distributed File System. Type 'help' for commands.", flush=True)
        interactive = sys.stdin.isatty()
        try:
            while True:
                if interactive:
                    print("> ", end="", flush=True)
                line = sys.stdin.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.dispatch(line):
                    break
        finally:
            self.shutdown()

    def shutdown(self):
        try:
            self.client.close()
        except (FSError, OSError):
            pass

    def dispatch(self, line):
        """Execute one command line; returns False when the shell should stop."""
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Error: invalid command quoting.", flush=True)
            return True
        if not parts:
            return True
        cmd, args = parts[0].lower(), parts[1:]
        handler = self.commands.get(cmd)
        if handler is None:
            print("Unknown command: %s. Type 'help' for usage." % cmd, flush=True)
            return True
        try:
            result = handler(args)
        except FSError as exc:
            print(str(exc), flush=True)
            return True
        except OSError as exc:
            print("Error: %s" % exc, flush=True)
            return True
        return result is not False

    @staticmethod
    def _usage(text):
        print("Usage: " + text, flush=True)

    # ------------------------------------------------------------- commands
    def cmd_help(self, args):
        print(HELP_TEXT, flush=True)

    def cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        if self.client.session_id is not None:
            print("Already logged in as %s. Please logout first." % self.client.username, flush=True)
            return
        self.client.login(args[0], args[1])
        print("Login successful. Welcome, %s!" % args[0], flush=True)

    def cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.", flush=True)
            return
        self.client.logout()
        print("Logged out successfully.", flush=True)

    def cmd_create(self, args):
        if len(args) != 2:
            return self._usage("create <filename> <permission>")
        self.client.create_file(args[0], args[1])
        print("File created successfully.", flush=True)

    def cmd_read(self, args):
        if len(args) != 1:
            return self._usage("read <filename>")
        content = self.client.read_file(args[0])
        source = "local cache (cache hit)" if self.client.last_read_hit else "storage server"
        print("File: %s | source: %s | size: %d bytes" % (
            args[0], source, len(content.encode("utf-8"))), flush=True)
        print("----- content begin -----", flush=True)
        print(content, flush=True)
        print("----- content end -----", flush=True)

    def cmd_write(self, args):
        if len(args) < 2:
            return self._usage('write <filename> "<content>"')
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.", flush=True)

    def cmd_delete(self, args):
        if len(args) != 1:
            return self._usage("delete <filename>")
        self.client.delete_file(args[0])
        print("File deleted successfully.", flush=True)

    def cmd_search(self, args):
        if len(args) != 1:
            return self._usage("search <keyword>")
        local, remote = self.client.search(args[0])
        print("Local cache matches: %d" % len(local), flush=True)
        for name in local:
            print("  - %s" % name, flush=True)
        print("Storage matches: %d" % len(remote), flush=True)
        for row in remote:
            locations = ", ".join(row["locations"]) or "none"
            print("  - %s (owner=%s, permission=%s, locations: %s)" % (
                row["name"], row["owner"], row["permission"], locations), flush=True)

    def cmd_ls(self, args):
        if len(args) > 1:
            return self._usage("ls [username]")
        owner = args[0] if args else self.client.username
        rows = self.client.list_files(args[0] if args else None)
        print("Files of %s: %d" % (owner, len(rows)), flush=True)
        for row in rows:
            replicas = ", ".join("%s=%s" % (n, s) for n, s in row["replicas"].items())
            print("  %-24s permission=%-9s size=%d bytes  replicas: %s" % (
                row["name"], row["permission"], row["size"], replicas), flush=True)

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.", flush=True)

    def cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.", flush=True)
            return
        for row in report:
            replicas = ", ".join("%s=%s" % (n, s) for n, s in row["replicas"].items())
            print("%s: %s | replicas: %s | consistent=%s" % (
                row["file_id"], row["action"], replicas, row["consistent"]), flush=True)
        ok = sum(1 for row in report if row["consistent"])
        print("Integrity check finished: %d/%d file(s) consistent." % (ok, len(report)), flush=True)

    def cmd_status(self, args):
        data = self.proxy.system_status()
        active = data["active_clients"]
        print("Active clients (%d/%d):" % (len(active), data["max_clients"]), flush=True)
        if not active:
            print("  (none)", flush=True)
        for rec in active:
            print("  %s  user=%s  session=%s  login=%s  status=%s" % (
                rec.get("client_id"), rec.get("username"), rec.get("session_id"),
                rec.get("login_time"), rec.get("status")), flush=True)
        print("Storage servers:", flush=True)
        for name, state in data["servers"].items():
            print("  %s: %s" % (name, state), flush=True)
        print("File distribution:", flush=True)
        for name, files in data["distribution"].items():
            print("  %s: %d file(s)" % (name, len(files)), flush=True)
            for entry in files:
                print("    - %s" % entry, flush=True)

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        print("System configuration:", flush=True)
        print("  Storage server count: %d" % len(cfg["storage_servers"]), flush=True)
        print("  Replicas per file: %d" % cfg["replicas"], flush=True)
        print("  Maximum client count: %d" % cfg["max_clients"], flush=True)
        print("  Cache capacity limit: %d files" % cfg["cache_size"], flush=True)
        print("  Operation timeout threshold: %d seconds" % cfg["operation_timeout"], flush=True)
        print("  Maximum file size: %d bytes" % cfg["max_file_size"], flush=True)

    def cmd_init(self, args):
        ensure_layout()
        config_store.ensure_config()
        print("System initialized.", flush=True)

    def cmd_cleanup(self, args):
        if self.client.session_id is not None:
            self.client.logout()
            print("Current session logged out.", flush=True)
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_layout()
        print("System data cleaned up. Configuration preserved.", flush=True)

    def cmd_exit(self, args):
        print("Goodbye.", flush=True)
        return False


def main():
    shell = Shell()
    shell.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
