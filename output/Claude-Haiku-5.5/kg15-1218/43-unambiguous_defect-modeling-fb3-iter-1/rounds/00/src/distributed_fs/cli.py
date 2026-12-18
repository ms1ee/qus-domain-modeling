"""Command line interface: reads commands line by line from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>    permission: full | writable | readonly | private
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


class Shell:
    def __init__(self, proxy, client, out=None):
        self.proxy = proxy
        self.client = client
        self.out = out or sys.stdout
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
        }

    def say(self, text=""):
        print(text, file=self.out)

    def execute(self, line):
        """Run one command line. Returns False when the shell should exit."""
        line = line.strip()
        if not line or line.startswith("#"):
            return True
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            self.say("Error: malformed command ({}).".format(exc))
            return True
        name, args = tokens[0].lower(), tokens[1:]
        if name == "exit":
            return False
        handler = self.commands.get(name)
        if handler is None:
            self.say("Unknown command: {}. Type 'help' for a list of commands.".format(name))
            return True
        try:
            handler(args)
        except DFSError as exc:
            self.say(str(exc))
        return True

    def shutdown(self):
        try:
            self.client.close()
        except OSError:
            pass

    # ------------------------------------------------------------------
    def _login(self, args):
        if len(args) != 2:
            return self.say("Usage: login <username> <password>")
        self.client.login(args[0], args[1])
        self.say("Login successful. Welcome, {}.".format(args[0]))

    def _logout(self, args):
        self.client.logout()
        self.say("Logged out successfully.")

    def _create(self, args):
        if len(args) != 2:
            return self.say("Usage: create <filename> <permission>")
        self.client.create_file(args[0], args[1])
        self.say("File created successfully.")

    def _read(self, args):
        if len(args) != 1:
            return self.say("Usage: read <filename>")
        content = self.client.read_file(args[0])
        self.say("--- {} (source: {}) ---".format(args[0], self.client.last_source))
        self.say(content)
        self.say("--- end of file ---")

    def _write(self, args):
        if len(args) < 2:
            return self.say('Usage: write <filename> "<content>"')
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        self.say("File written successfully.")

    def _delete(self, args):
        if len(args) != 1:
            return self.say("Usage: delete <filename>")
        self.client.delete_file(args[0])
        self.say("File deleted successfully.")

    def _search(self, args):
        if len(args) != 1:
            return self.say("Usage: search <keyword>")
        cached, results = self.client.search(args[0])
        self.say("Local cache matches: " + (", ".join(cached) if cached else "none"))
        if not results:
            self.say("Storage server matches: none")
        for item in results:
            self.say("Storage server match: {} (owner: {}, permission: {}, servers: {})".format(
                item["file_name"], item["owner"], item["permission"],
                ", ".join(item["servers"]) or "none"))

    def _ls(self, args):
        if len(args) > 1:
            return self.say("Usage: ls [username]")
        owner = args[0] if args else None
        items = self.client.list_files(owner)
        if not items:
            return self.say("No files found.")
        for item in items:
            self.say("{}  owner={}  permission={}  size={} bytes  "
                     "distribution={} ({}/{} replicas)".format(
                         item["file_name"], item["owner"], item["permission"],
                         item["size"], ", ".join(item["servers"]) or "none",
                         len(item["servers"]), len(item["replicas"])))

    def _clear_cache(self, args):
        self.client.clear_cache()
        self.say("Cache cleared.")

    def _integrity(self, args):
        results = self.client.integrity()
        if not results:
            return self.say("No files to check.")
        for item in results:
            if item["status"] == "skipped":
                self.say("{}: skipped ({})".format(item["file_id"], item.get("detail", "")))
                continue
            replicas = " ".join("{}={}".format(s, st) for s, st in item["replicas"].items())
            self.say("{}: {} [{}]".format(item["file_id"], item["status"], replicas))

    def _status(self, args):
        data = self.client.status()
        active = data["active_clients"]
        self.say("Active clients: {}/{}".format(len(active), data["max_clients"]))
        for record in active:
            self.say("  {} user={} status={}".format(
                record["client_id"], record["username"], record["login_status"]))
        self.say("Storage servers:")
        for name, state in data["servers"].items():
            self.say("  {}: {}".format(name, state))
        self.say("File distribution:")
        if not data["files"]:
            self.say("  none")
        for file_id, info in data["files"].items():
            self.say("  {} (owner: {}): {}".format(
                file_id, info["owner"], ", ".join(info["servers"]) or "none"))

    def _config(self, args):
        data = self.client.config()
        self.say("Storage server count: {}".format(data["storage_server_count"]))
        self.say("Maximum clients: {}".format(data["max_clients"]))
        self.say("Cache capacity limit: {} files".format(data["cache_capacity_limit"]))
        self.say("Operation timeout: {} seconds".format(data["operation_timeout_seconds"]))

    def _init(self, args):
        self.proxy.init_system()
        self.say("System initialized.")

    def _cleanup(self, args):
        self.client.cleanup()
        self.say("System cleanup completed.")

    def _help(self, args):
        self.say(HELP_TEXT)


def run():
    """Read commands from stdin until exit or end of input. Returns exit code."""
    try:
        proxy = Proxy()
    except OSError as exc:
        print("Error: cannot initialise system ({}).".format(exc))
        return 1
    client = Client(proxy)
    shell = Shell(proxy, client)
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = sys.stdin.readline()
            if line == "":
                break
            if not shell.execute(line):
                break
    finally:
        shell.shutdown()
    return 0
