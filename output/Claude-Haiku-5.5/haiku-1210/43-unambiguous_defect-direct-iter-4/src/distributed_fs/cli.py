"""Command-line interface. Commands are read line by line from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  init                              Initialize the system directories and default config
  login <username> <password>       Log in (default users: user1/password123, user2/password234, user3/password345)
  logout                            Log out and release local resources
  create <filename> <permission>    Create a file; permission: full, writable, readonly, private
  read <filename>                   Read a file (served from local cache when valid)
  write <filename> "<content>"      Write text content to a file
  delete <filename>                 Delete a file
  search <keyword>                  Search local cache and storage servers by file name
  ls [username]                     List files of a user and their replica distribution
  clear-cache                       Clear the local cache
  integrity                         Check and repair replica consistency
  status                            Show active clients, storage servers and file distribution
  config                            Show core system configuration
  cleanup                           Delete all user data, keep config/
  exit                              Exit the system
  help                              Show this help"""


class Shell:
    def __init__(self, stdin=None, stdout=None):
        self.stdin = stdin if stdin is not None else sys.stdin
        self.stdout = stdout if stdout is not None else sys.stdout
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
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
        }

    def out(self, text=""):
        self.stdout.write(text + "\n")
        self.stdout.flush()

    def _require_login(self):
        if self.client.session_id is None:
            raise FSError("Not logged in. Use: login <username> <password>")

    # ---------------------------------------------------------------- loop

    def run(self):
        interactive = hasattr(self.stdin, "isatty") and self.stdin.isatty()
        try:
            while True:
                if interactive:
                    self.stdout.write("fs> ")
                    self.stdout.flush()
                line = self.stdin.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.dispatch(line):
                    break
        finally:
            self.shutdown()
        return 0

    def shutdown(self):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FSError:
                pass
        self.client.close()

    def dispatch(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        try:
            parts = shlex.split(line)
        except ValueError as exc:
            self.out("Invalid command syntax: %s" % exc)
            return True
        if not parts:
            return True
        command, args = parts[0].lower(), parts[1:]
        if command in ("exit", "quit"):
            self.out("Goodbye.")
            return False
        handler = self.handlers.get(command)
        if handler is None:
            self.out("Unknown command: %s. Type 'help' for usage." % command)
            return True
        try:
            handler(args)
        except FSError as exc:
            self.out(str(exc))
        except OSError as exc:
            self.out("Error: %s" % exc)
        return True

    # ------------------------------------------------------------ commands

    def cmd_help(self, args):
        self.out(HELP_TEXT)

    def cmd_init(self, args):
        self.proxy.initialize()
        self.out("System initialized successfully.")

    def cmd_login(self, args):
        if len(args) != 2:
            raise FSError("Usage: login <username> <password>")
        if self.client.session_id is not None:
            raise FSError("Already logged in as %s. Please logout first." % self.client.username)
        self.client.login(args[0], args[1])
        self.out("Login successful. Welcome, %s!" % args[0])

    def cmd_logout(self, args):
        self._require_login()
        username = self.client.username
        self.client.logout()
        self.out("Logged out successfully. Goodbye, %s." % username)

    def cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            raise FSError("Usage: create <filename> <permission>")
        self.client.create_file(args[0], args[1].lower())
        self.out("File created successfully.")

    def cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            raise FSError("Usage: read <filename>")
        name = args[0]
        hits_before = self.client.cache_hits
        content = self.client.read_file(name)
        source = "cache" if self.client.cache_hits > hits_before else "storage"
        info = self.proxy.get_file_info(self.client.session_id, name)
        self.out(content if content else "(empty file)")
        self.out("--- file=%s owner=%s permission=%s size=%d bytes replicas=%s source=%s" % (
            name,
            info["owner"],
            info["permission"],
            info["size"],
            ",".join(info["replicas"]) or "none",
            source,
        ))

    def cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            raise FSError('Usage: write <filename> "<content>"')
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        self.out("File written successfully.")

    def cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            raise FSError("Usage: delete <filename>")
        self.client.delete_file(args[0])
        self.out("File deleted successfully.")

    def cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            raise FSError("Usage: search <keyword>")
        keyword = args[0]
        cached = self.client.search_cache(keyword)
        stored = self.proxy.search(self.client.session_id, keyword)
        if not cached and not stored:
            self.out("No matching files found.")
            return
        self.out("Search results for '%s':" % keyword)
        for name in cached:
            self.out("  [cache] %s" % name)
        for item in stored:
            self.out("  [%s] %s (owner=%s, permission=%s)" % (
                ", ".join(item["replicas"]) or "no replicas",
                item["file_name"],
                item["owner"],
                item["permission"],
            ))

    def cmd_ls(self, args):
        self._require_login()
        if len(args) > 1:
            raise FSError("Usage: ls [username]")
        owner = args[0] if args else None
        files = self.proxy.list_files(self.client.session_id, owner)
        if not files:
            self.out("No files found.")
            return
        self.out("%-28s %-10s %-11s %-8s %s" % ("FILE", "OWNER", "PERMISSION", "SIZE", "REPLICAS"))
        for item in files:
            self.out("%-28s %-10s %-11s %-8s %s" % (
                item["file_name"],
                item["owner"],
                item["permission"],
                str(item["size"]),
                ",".join(item["replicas"]) or "none",
            ))

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        self.out("Cache cleared.")

    def cmd_integrity(self, args):
        self._require_login()
        report = self.proxy.integrity_check(self.client.session_id)
        if not report:
            self.out("No files to check.")
            return
        consistent = 0
        for entry in report:
            if entry.get("note") == "busy":
                verdict = "SKIPPED (file is being written, retry later)"
            elif entry["consistent"]:
                verdict = "CONSISTENT"
                consistent += 1
            elif not entry["valid"]:
                verdict = "LOST (no valid replica)"
            else:
                verdict = "INCONSISTENT"
            states = " ".join(
                "%s=%s" % (server, state) for server, state in sorted(entry["replicas"].items())
            )
            extra = ""
            if entry["repaired"]:
                extra = " (repaired: %s)" % ", ".join(entry["repaired"])
            self.out("%s: %s -> %s%s" % (
                entry["identifier"], states or "no replicas", verdict, extra))
        self.out("Checked %d file(s): %d consistent, %d not consistent." % (
            len(report), consistent, len(report) - consistent))

    def cmd_status(self, args):
        status = self.proxy.system_status()
        active = status["active_clients"]
        self.out("Active clients: %d / %d" % (len(active), status["max_clients"]))
        for client in active:
            self.out("  %s  user=%s  session=%s  since=%s" % (
                client["client_id"], client["username"], client["session_id"],
                client["login_time"]))
        self.out("Storage servers:")
        for name, info in status["servers"].items():
            self.out("  %s: %s, %d file(s)" % (name, info["status"], info["files"]))
        self.out("File distribution:")
        if not status["distribution"]:
            self.out("  (no files)")
        for item in status["distribution"]:
            self.out("  %s -> %s" % (item["identifier"], ", ".join(item["replicas"]) or "none"))

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg.get("storage_servers", [])
        self.out("Storage servers: %d (%s)" % (len(servers), ", ".join(servers)))
        self.out("Maximum clients: %d" % cfg.get("max_clients", 3))
        self.out("Cache capacity limit: %d files" % cfg.get("cache_size", 5))
        self.out("Operation timeout threshold: %s seconds" % cfg.get("operation_timeout", 30))

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.out("System data cleaned up. Configuration preserved.")


def main(stdin=None, stdout=None):
    shell = Shell(stdin=stdin, stdout=stdout)
    return shell.run()
