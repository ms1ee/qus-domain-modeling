"""Command-line interface: reads commands line by line from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file (cache first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files and their replica distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica integrity
  status                             Show active clients, servers and file distribution
  config                             Show system configuration
  init                               Initialize the system directories
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Log out (if needed) and exit
"""


def _format_distribution(distribution):
    return " ".join("%s=%s" % (s, "YES" if ok else "NO") for s, ok in distribution.items())


class CommandLineInterface:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.commands = {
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
            "exit": self.cmd_exit,
            "quit": self.cmd_exit,
        }

    # ------------------------------------------------------------ loop

    def run(self, stream=None):
        stream = stream or sys.stdin
        interactive = False
        try:
            interactive = stream.isatty()
        except (AttributeError, ValueError):
            pass
        try:
            while True:
                if interactive:
                    prompt = "%s> " % (self.client.username or "guest")
                    print(prompt, end="", flush=True)
                line = stream.readline()
                if not line:
                    break
                if not self.execute(line):
                    break
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()
        return 0

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass

    def execute(self, line):
        """Execute one command line. Returns False when the session should end."""
        line = line.strip()
        if not line or line.startswith("#"):
            return True
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print("Error: invalid command syntax (%s)." % exc)
            return True
        command, args = tokens[0].lower(), tokens[1:]
        handler = self.commands.get(command)
        if handler is None:
            print("Unknown command: %s. Type 'help' for a list of commands." % command)
            return True
        result = None
        try:
            result = handler(args)
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the interactive system alive
            print("Error: %s" % exc)
        return result is not False

    # ------------------------------------------------------------ commands

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        username, password = args
        self.client.login(username, password)
        print("Login successful. Welcome, %s!" % username)

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out successfully.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        print(self.client.create_file(args[0], args[1]))

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        print(self.client.read_file(args[0]))

    def cmd_write(self, args):
        if not args:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        print(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        keyword = args[0]
        self.client._require_session()
        cached = self.client.search_cache(keyword)
        print("Local cache matches:")
        if cached:
            for name in cached:
                print("  %s" % name)
        else:
            print("  (none)")
        results = self.client.search_files(keyword)
        print("Storage matches:")
        if not results:
            print("  (none)")
        for item in results:
            locations = [s for s, ok in item["distribution"].items() if ok]
            print("  %s  owner=%s  permission=%s  locations=%s" % (
                item["file_name"], item["owner"], item["permission"],
                ",".join(locations) or "none"))

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        owner = args[0] if args else None
        target = owner or self.client.username or "-"
        records = self.client.list_files(owner)
        if not records:
            print("No files found for %s." % target)
            return
        print("Files of %s:" % target)
        print("%-24s %-10s %-10s %8s  %s" % ("FILE", "OWNER", "PERMISSION", "SIZE", "DISTRIBUTION"))
        for item in records:
            print("%-24s %-10s %-10s %8s  %s" % (
                item["file_name"], item["owner"], item["permission"], item["size"],
                _format_distribution(item["distribution"])))

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        report = self.client.integrity_check()
        if report["restored_servers"]:
            print("Restored storage directories: %s" % ", ".join(report["restored_servers"]))
        if not report["files"]:
            print("No files to check.")
            return
        for item in report["files"]:
            statuses = " ".join("%s=%s" % (s, st.upper())
                                for s, st in item.get("statuses", {}).items())
            line = "%s (%s): %s -> %s" % (item["file_name"], item["owner"],
                                          statuses or "-", item["result"])
            if item.get("repaired"):
                line += " (repaired: %s)" % ", ".join(item["repaired"])
            print(line)

    def cmd_status(self, args):
        status = self.proxy.system_status()
        print("Active clients:")
        if not status["active_clients"]:
            print("  (none)")
        for info in status["active_clients"]:
            print("  %s user=%s pid=%s session=%s" % (
                info.get("client_id"), info.get("username"), info.get("pid"),
                info.get("session_id")))
        print("Storage servers:")
        for name, state in status["servers"].items():
            print("  %s: %s" % (name, state))
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for file_id in sorted(status["files"]):
            info = status["files"][file_id]
            print("  %s: %s" % (file_id, ", ".join(info["locations"]) or "none"))

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg.get("storage_servers", [])
        print("Storage servers: %d (%s)" % (len(servers), ", ".join(servers)))
        print("Maximum clients: %s" % cfg.get("max_clients"))
        print("Cache capacity limit: %s files" % cfg.get("cache_size"))
        print("Operation timeout: %s seconds" % cfg.get("operation_timeout"))

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        self.client.clear_cache()
        print(self.proxy.cleanup_system())

    def cmd_help(self, args):
        print(HELP_TEXT, end="")

    def cmd_exit(self, args):
        print("Goodbye.")
        return False


def main():
    cli = CommandLineInterface()
    return cli.run(sys.stdin)
