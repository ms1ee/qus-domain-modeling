"""Command interpreter reading commands line by line from stdin."""

import shlex
import sys

from distributed_fs import settings
from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: writable | readonly | private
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
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self._commands = {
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
        }

    # ----- main loop -----------------------------------------------------

    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        try:
            while self.running:
                if interactive:
                    sys.stdout.write("dfs> ")
                    sys.stdout.flush()
                line = stream.readline()
                if not line:
                    break
                self.execute(line)
        finally:
            self.shutdown()
        return 0

    def execute(self, line):
        line = line.strip()
        if not line or line.startswith("#"):
            return
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print("Invalid command syntax: {}".format(exc))
            sys.stdout.flush()
            return
        name = tokens[0].lower()
        handler = self._commands.get(name)
        if handler is None:
            print("Unknown command: {}. Type 'help' for usage.".format(tokens[0]))
        else:
            try:
                handler(tokens[1:])
            except FSError as exc:
                print(str(exc))
            except OSError as exc:
                print("System error: {}".format(exc))
        sys.stdout.flush()

    def shutdown(self):
        if self.client.is_logged_in():
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.logout()
        self.client.cleanup()
        sys.stdout.flush()

    def _require_login(self):
        if not self.client.is_logged_in():
            print("Not logged in. Please login first.")
            return False
        return True

    # ----- commands ------------------------------------------------------

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.is_logged_in():
            print("Already logged in as {}. Please logout first.".format(self.client.username))
            return
        username, password = args
        try:
            session_id = self.proxy.login(username, password)
        except FSError as exc:
            print(str(exc))
            return
        self.client.bind_session(session_id, username)
        print("Login successful.")

    def cmd_logout(self, args):
        if not self._require_login():
            return
        try:
            self.proxy.logout(self.client.session_id)
        except FSError:
            pass
        self.client.logout()
        print("Logged out successfully.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        if not self._require_login():
            return
        self.proxy.create_file(self.client.session_id, args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        if not self._require_login():
            return
        name = args[0]
        self.proxy.check_access(self.client.session_id, name, "read")
        content = self.client.read_file(name)
        print("--- Content of {} ---".format(name))
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        if not self._require_login():
            return
        name = args[0]
        content = " ".join(args[1:])
        self.client.write_file(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        if not self._require_login():
            return
        self.client.delete_file(args[0])
        self.client.forget(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        if not self._require_login():
            return
        keyword = args[0]
        cache_matches = self.client.search_cache(keyword)
        server_matches = self.proxy.search_files(self.client.session_id, keyword)
        total = len(cache_matches) + len(server_matches)
        if total == 0:
            print("No matching files found.")
            return
        print("Found {} match(es):".format(total))
        for name in cache_matches:
            print("  [cache] {}".format(name))
        for item in server_matches:
            locations = ", ".join(item["locations"]) if item["locations"] else "none"
            print("  {} (owner: {}, locations: {})".format(item["file_id"], item["owner"], locations))

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        if not self._require_login():
            return
        owner = args[0] if args else None
        files = self.proxy.list_files(self.client.session_id, owner)
        if not files:
            print("No files found.")
            return
        for item in files:
            replicas = " ".join("{}={}".format(s, st) for s, st in item["replicas"].items())
            print("{} owner={} permission={} size={}B replicas: {}".format(
                item["file_id"], item["owner"], item["permission"], item["size"], replicas))

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        for item in report:
            existence = " ".join("{}={}".format(s, st) for s, st in item["existence"].items())
            print("{}: existence[{}] replicas={} integrity={}".format(
                item["file_id"], existence, item["replica_state"], item["integrity"]))
        print("Integrity check completed.")

    def cmd_status(self, args):
        status = self.proxy.system_status()
        print("Active Sessions: {} / {}".format(status["active_sessions"], status["max_clients"]))
        print("Storage servers:")
        for name, state in status["servers"].items():
            print("  {}: {}".format(name, state))
        print("File distribution:")
        if not status["distribution"]:
            print("  (no files)")
        for file_id, locations in status["distribution"].items():
            print("  {}: {}".format(file_id, ", ".join(locations) if locations else "none"))

    def cmd_config(self, args):
        conf = self.proxy.config_summary()
        servers = conf["storage_servers"]
        print("Storage servers: {} ({})".format(len(servers), ", ".join(servers)))
        print("Maximum clients: {}".format(conf["max_clients"]))
        print("Cache capacity: {} files".format(conf["cache_size"]))
        print("Operation timeout: {} seconds".format(conf["operation_timeout"]))

    def cmd_init(self, args):
        settings.ensure_layout(self.proxy.system_config["storage_servers"])
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        self.running = False
        print("Goodbye.")


def main():
    shell = Shell()
    return shell.run(sys.stdin)
