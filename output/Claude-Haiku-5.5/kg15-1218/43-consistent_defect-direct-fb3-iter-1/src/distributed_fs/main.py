"""Command-line entry point. Run as: python src/distributed_fs/main.py"""
import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402
from distributed_fs.utils import FSError  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in (up to 3 concurrent clients)
  logout                             Log out and clean up the local cache
  create <filename> [permission]     Create a file; permission: writable|readonly|private|shared (default private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and all storage servers
  ls                                 List your files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all replicas
  status                             Show active sessions and storage servers
  config                             Show system configuration
  init                               Create the system directory structure
  cleanup                            Delete all user data (configuration is kept)
  help                               Show this help
  exit                               Log out (if logged in) and exit"""


class Shell:
    def __init__(self, proxy, client, out=None):
        self.proxy = proxy
        self.client = client
        self.out = out or sys.stdout
        self.handlers = {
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
            "clear_cache": self.cmd_clear_cache,
            "integrity": self.cmd_integrity,
            "status": self.cmd_status,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
        }

    def say(self, text=""):
        print(text, file=self.out, flush=True)

    # ------------------------------------------------------------ loop

    def run(self, stream):
        self.say("Distributed File System ready. Type 'help' for commands.")
        while True:
            raw = stream.readline()
            if raw == "":
                break
            line = raw.strip()
            if not line:
                continue
            if not self.execute(line):
                break
        self.shutdown()

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            self.say("Invalid command: unbalanced quotes.")
            return True
        if not tokens:
            return True
        command = tokens[0].lower()
        args = tokens[1:]
        if command == "exit":
            self.say("Goodbye.")
            return False
        handler = self.handlers.get(command)
        if handler is None:
            self.say("Unknown command: %s. Type 'help' for commands." % command)
            return True
        try:
            handler(args)
        except FSError as exc:
            self.say(str(exc))
        except Exception as exc:  # keep the shell alive on unexpected errors
            self.say("Error: %s" % exc)
        return True

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError as exc:
                self.say(str(exc))

    # --------------------------------------------------------- commands

    def cmd_help(self, args):
        self.say(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) < 2:
            self.say("Usage: login <username> <password>")
            return
        self.client.login(args[0], args[1])
        self.say("Login successful.")

    def cmd_logout(self, args):
        if not self.client.session_id:
            self.say("Not logged in.")
            return
        self.say(self.client.logout())

    def cmd_create(self, args):
        if not args:
            self.say("Usage: create <filename> [writable|readonly|private|shared]")
            return
        permission = args[1] if len(args) > 1 else "private"
        self.say(self.client.create_file(args[0], permission))

    def cmd_read(self, args):
        if not args:
            self.say("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        self.say("--- Content of %s ---" % args[0])
        self.say(content)

    def cmd_write(self, args):
        if len(args) < 2:
            self.say('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        self.say(self.client.write_file(args[0], content))

    def cmd_delete(self, args):
        if not args:
            self.say("Usage: delete <filename>")
            return
        self.say(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if not args:
            self.say("Usage: search <keyword>")
            return
        keyword = args[0]
        result = self.client.search(keyword)
        self.say("Search results for '%s':" % keyword)
        if not result["cache"] and not result["servers"]:
            self.say("  No matching files.")
        for name in result["cache"]:
            self.say("  [cache] %s" % name)
        for row in result["servers"]:
            self.say("  [servers] %s_%s  permission=%s  locations=%s" % (
                row["owner"], row["name"], row["permission"],
                ", ".join(row["locations"]) or "none"))

    def cmd_ls(self, args):
        rows = self.client.list_files()
        if not rows:
            self.say("No files.")
            return
        self.say("%-24s %-10s %-9s %s" % ("NAME", "PERMISSION", "REPLICAS", "LOCATIONS"))
        for row in rows:
            self.say("%-24s %-10s %-9s %s" % (
                row["name"],
                row["permission"],
                "%d/%d" % (len(row["locations"]), row["expected"]),
                ", ".join(row["locations"]) or "none"))

    def cmd_clear_cache(self, args):
        self.say(self.client.clear_cache())

    def cmd_integrity(self, args):
        rows = self.proxy.integrity()
        if not rows:
            self.say("No files to check.")
            return
        self.say("Integrity check for %d file(s):" % len(rows))
        recovered_any = False
        for row in rows:
            replicas = " ".join("%s=%s" % (s, st) for s, st in sorted(row["replicas"].items()))
            self.say("  %s (owner %s): %s | %s" % (row["name"], row["owner"], row["status"], replicas))
            if row["recovered"]:
                recovered_any = True
                self.say("    recovered replicas on: %s" % ", ".join(row["recovered"]))
        if not recovered_any:
            self.say("No replicas needed recovery.")
        self.say("Integrity check complete.")

    def cmd_status(self, args):
        info = self.proxy.status()
        self.say("Active Sessions: %d / %d" % (info["active_count"], info["max_clients"]))
        if info["active_users"]:
            self.say("Active users: %s" % ", ".join(info["active_users"]))
        self.say("Storage servers:")
        for server in info["servers"]:
            self.say("  %s: %s (files: %d)" % (server["name"], server["status"], server["files"]))
        self.say("Disk usage: %d bytes" % info["disk_usage"])

    def cmd_config(self, args):
        cfg = self.proxy.get_config()
        self.say("Storage servers: %d" % cfg["storage_server_count"])
        self.say("Maximum clients: %d" % cfg["max_clients"])
        self.say("Cache capacity: %d files" % cfg["cache_capacity"])
        self.say("Operation timeout: %d seconds" % cfg["operation_timeout"])

    def cmd_init(self, args):
        self.say(self.proxy.init_system())

    def cmd_cleanup(self, args):
        self.client.clear_cache()
        self.say(self.proxy.cleanup())


def main():
    proxy = Proxy()
    client = Client(proxy)
    shell = Shell(proxy, client)
    shell.run(sys.stdin)


if __name__ == "__main__":
    main()
