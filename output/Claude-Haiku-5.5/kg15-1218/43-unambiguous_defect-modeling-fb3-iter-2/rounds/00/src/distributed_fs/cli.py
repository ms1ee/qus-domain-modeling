"""Command line interface reading commands from stdin."""
import shlex
import shutil
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Available commands:
  login <username> <password>        Log in as a user
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file (cache first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica integrity
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete user data (config/ is preserved)
  help                               Show this help
  exit                               Exit the system"""


def _table(headers, rows):
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    lines = ["  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))]
    lines.append("  ".join("-" * w for w in widths))
    for row in rows:
        lines.append("  ".join(str(c).ljust(widths[i]) for i, c in enumerate(row)))
    return lines


def _fmt_distribution(distribution):
    return ", ".join("%s=%s" % (s, st) for s, st in distribution.items()) or "-"


class Shell:
    def __init__(self, out=None):
        self.out = out or sys.stdout
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self.handlers = {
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
            "help": self.cmd_help,
        }

    def say(self, text=""):
        print(text, file=self.out, flush=True)

    # ------------------------------------------------------------ dispatch
    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            self.say("Invalid command syntax: %s" % exc)
            return
        if not tokens:
            return
        name, args = tokens[0].lower(), tokens[1:]
        if name in ("exit", "quit"):
            self.running = False
            return
        handler = self.handlers.get(name)
        if handler is None:
            self.say("Unknown command: %s. Type 'help' for available commands." % name)
            return
        try:
            handler(args)
        except FSError as exc:
            self.say(str(exc))
        except OSError as exc:
            self.say("Error: %s" % exc)

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass
        self.client.dispose()

    # ------------------------------------------------------------ commands
    def cmd_help(self, args):
        self.say(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            return self.say("Usage: login <username> <password>")
        self.client.login(args[0], args[1])
        self.say("Login successful. Welcome, %s!" % args[0])

    def cmd_logout(self, args):
        self.client.logout()
        self.say("Logged out successfully.")

    def cmd_create(self, args):
        if len(args) not in (1, 2):
            return self.say("Usage: create <filename> <permission>")
        permission = args[1] if len(args) == 2 else "private"
        self.client.create_file(args[0], permission)
        self.say("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            return self.say("Usage: read <filename>")
        content = self.client.read_file(args[0])
        self.say("--- %s (source: %s) ---" % (args[0], self.client.last_read_source))
        self.out.write(content)
        if content and not content.endswith("\n"):
            self.out.write("\n")
        self.say("--- end of file ---")

    def cmd_write(self, args):
        if len(args) < 2:
            return self.say('Usage: write <filename> "<content>"')
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        self.say("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            return self.say("Usage: delete <filename>")
        self.client.delete_file(args[0])
        self.say("File deleted successfully.")

    def cmd_search(self, args):
        keyword = " ".join(args).strip()
        if not keyword:
            return self.say("Usage: search <keyword>")
        cached = self.client.search_cache(keyword)
        remote = self.client.search_files(keyword)
        self.say("Local cache matches:")
        if cached:
            for name in cached:
                self.say("  - %s" % name)
        else:
            self.say("  (none)")
        self.say("Storage server matches:")
        if remote:
            for r in remote:
                self.say("  - %s  owner=%s  permission=%s  access=%s  replicas=%s" % (
                    r["key"], r["owner"], r["permission"],
                    "yes" if r["readable"] else "no",
                    _fmt_distribution(r["distribution"])))
        else:
            self.say("  (none)")

    def cmd_ls(self, args):
        if len(args) > 1:
            return self.say("Usage: ls [username]")
        owner = args[0] if args else None
        files = self.client.list_files(owner)
        if not files:
            return self.say("No files found.")
        rows = [(f["file_name"], f["owner"], f["permission"], f["size"],
                 _fmt_distribution(f["distribution"])) for f in files]
        for line in _table(["FILE", "OWNER", "PERMISSION", "SIZE", "DISTRIBUTION"], rows):
            self.say(line)

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        self.say("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            return self.say("No files to check.")
        for r in results:
            line = "%s: %s | %s" % (r["file"], r["consistency"], _fmt_distribution(r["replicas"]))
            if r["recovery_time"] is not None:
                line += " | recovery time %.4fs" % r["recovery_time"]
            self.say(line)

    def cmd_status(self, args):
        st = self.proxy.system_status()
        self.say("Active clients:")
        if st["clients"]:
            rows = [(c["client_id"], c["username"], c["pid"], c["created_at"],
                     c["session_id"][:8]) for c in st["clients"]]
            for line in _table(["CLIENT", "USER", "PID", "CONNECTED AT", "SESSION"], rows):
                self.say("  " + line)
        else:
            self.say("  (none)")
        self.say("Storage servers:")
        rows = [(s["server"], s["health"], s["files"]) for s in st["servers"]]
        for line in _table(["SERVER", "HEALTH", "REPLICAS"], rows):
            self.say("  " + line)
        self.say("File distribution:")
        if st["files"]:
            rows = [(f["key"], f["owner"], f["size"], _fmt_distribution(f["distribution"]))
                    for f in st["files"]]
            for line in _table(["FILE", "OWNER", "SIZE", "REPLICAS"], rows):
                self.say("  " + line)
        else:
            self.say("  (no files)")

    def cmd_config(self, args):
        cfg = self.proxy.get_config()
        self.say("Storage server count: %d" % cfg["storage_server_count"])
        self.say("Maximum clients: %d" % cfg["max_clients"])
        self.say("Cache capacity limit: %d files" % cfg["cache_size"])
        self.say("Operation timeout threshold: %d seconds" % cfg["operation_timeout"])

    def cmd_init(self, args):
        self.proxy.init_system()
        self.say("System initialized.")

    def cmd_cleanup(self, args):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass
        self.proxy.cleanup_system()
        self.say("System cleaned up.")


def run(stdin=None, stdout=None):
    shell = Shell(stdout or sys.stdout)
    stream = stdin or sys.stdin
    try:
        for line in stream:
            shell.execute(line.rstrip("\r\n"))
            if not shell.running:
                break
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
    return 0
