"""Command-line interface: reads commands line by line from stdin."""
import sys

from distributed_fs.client import Client
from distributed_fs.errors import ProxyError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>      permission: full | writable | readonly | private
  read <filename>
  write <filename> "<content>"        use \\n for new lines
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


def parse_content(text):
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        text = text[1:-1]
    return text.replace("\\n", "\n").replace("\\t", "\t")


class Shell:
    def __init__(self, proxy, client):
        self.proxy = proxy
        self.client = client
        self.commands = {
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "exit": self.cmd_exit,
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
        }

    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
                sys.stdout.flush()
        finally:
            self.shutdown()

    def execute(self, line):
        parts = line.split(None, 1)
        name = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        handler = self.commands.get(name)
        if handler is None:
            print("Unknown command: %s. Type 'help' for a list of commands." % name)
            return True
        try:
            return handler(rest) is not False
        except ProxyError as exc:
            print(exc.message)
        except Exception as exc:  # keep the shell alive on unexpected errors
            print("Error: %s" % exc)
        return True

    def shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except ProxyError:
                pass
        self.client.release()

    def _require_login(self):
        if not self.client.session_id:
            raise ProxyError("Not logged in. Use: login <username> <password>", 401)

    # ------------------------------------------------------------ commands

    def cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print("Already logged in as %s. Logout first." % self.client.username)
            return
        session_id = self.proxy.login(args[0], args[1])
        self.client.attach(session_id, args[0])
        print("Login successful. Welcome, %s." % args[0])

    def cmd_logout(self, rest):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.proxy.logout(self.client.session_id)
        self.client.release()
        print("Logged out successfully.")

    def cmd_exit(self, rest):
        print("Goodbye.")
        return False

    def cmd_create(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        print(self.client.read_file(args[0]))

    def cmd_write(self, rest):
        parts = rest.strip().split(None, 1)
        if len(parts) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        self.client.write_file(parts[0], parse_content(parts[1].strip()))
        print("File written successfully.")

    def cmd_delete(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        self._require_login()
        cached = self.client.search_cache(keyword)
        print("Cache: " + (", ".join(cached) if cached else "no matches"))
        matches = self.proxy.search_files(self.client.session_id, keyword)
        if not matches:
            print("Storage: no matches")
            return
        print("Storage:")
        for item in matches:
            locations = ", ".join(item["locations"]) or "no replicas"
            print("  %s (owner=%s) on %s" % (item["file_id"], item["owner"], locations))

    def cmd_ls(self, rest):
        self._require_login()
        target = rest.strip() or None
        owner = target or self.client.username
        files = self.proxy.list_files(self.client.session_id, target)
        if not files:
            print("No files found for %s." % owner)
            return
        print("Files of %s:" % owner)
        for item in files:
            distribution = ", ".join(
                "%s=%s" % (sid, state) for sid, state in item["distribution"].items()
            )
            print("  %s | permission=%s | size=%d bytes | %s" % (
                item["file_id"], item["permission"], item["size"], distribution or "-"
            ))

    def cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        print("Integrity check results:")
        for item in report:
            replicas = ", ".join("%s=%s" % (sid, st) for sid, st in item["replicas"].items())
            print("  %s: %s (%s)" % (item["file_id"], item["consistency"], replicas))

    def cmd_status(self, rest):
        info = self.proxy.status()
        print("Active clients:")
        if not info["clients"]:
            print("  none")
        for client in info["clients"]:
            print("  %s user=%s pid=%s login_time=%s" % (
                client["client_id"], client["username"], client["pid"], client["login_time"]
            ))
        print("Storage servers:")
        for server in info["servers"]:
            print("  %s status=%s files=%d path=%s" % (
                server["server_id"], server["status"], server["file_count"], server["directory"]
            ))
        print("File distribution:")
        if not info["distribution"]:
            print("  none")
        for file_id, locations in info["distribution"].items():
            print("  %s: %s" % (file_id, ", ".join(locations) if locations else "no replicas"))

    def cmd_config(self, rest):
        cfg = self.proxy.system_config
        print("Storage server count: %d" % cfg["storage_server_count"])
        print("Maximum clients: %d" % cfg["max_clients"])
        print("Cache capacity limit: %d" % cfg["cache_size"])
        print("Operation timeout (seconds): %d" % cfg["operation_timeout"])

    def cmd_init(self, rest):
        self.proxy.initialize()
        print("System initialized.")

    def cmd_cleanup(self, rest):
        self.client.clear_cache()
        self.proxy.cleanup()
        print("System cleaned up.")

    def cmd_help(self, rest):
        print(HELP_TEXT)


def run():
    try:
        proxy = Proxy()
        client = Client(proxy)
        Shell(proxy, client).run(sys.stdin)
    except KeyboardInterrupt:
        print()
        return 130
    return 0
