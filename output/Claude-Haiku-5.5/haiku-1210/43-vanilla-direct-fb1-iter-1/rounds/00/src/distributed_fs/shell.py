"""Command interpreter reading commands from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy
from distributed_fs.settings import load_system_config

HELP_TEXT = """Commands:
  login <username> <password>       Log in
  logout                            Log out of the current session
  create <filename> <permission>    Create a file (full, writable, readonly, private)
  read <filename>                   Read a file
  write <filename> "<content>"      Write content to a file
  delete <filename>                 Delete a file
  search <keyword>                  Search local cache and storage servers
  ls [username]                     List files of a user (default: yourself)
  clear-cache                       Clear the local cache
  integrity                         Check replicas and recover damaged ones
  status                            Show system status
  config                            Show system configuration
  init                              Create the directory structure
  cleanup                           Delete all user data (config/ is kept)
  help                              Show this help
  exit                              Log out (if needed) and exit"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self.handlers = {
            "help": self._help,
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
            "exit": self._exit,
        }

    # ------------------------------------------------------------ main loop

    def run(self):
        interactive = sys.stdin.isatty()
        try:
            while self.running:
                if interactive:
                    sys.stdout.write("dfs> ")
                    sys.stdout.flush()
                line = sys.stdin.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                self.execute(line)
        except KeyboardInterrupt:
            pass
        finally:
            self._shutdown()

    def execute(self, line):
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Error: unbalanced quotes in command.")
            return
        if not parts:
            return
        command, args = parts[0].lower(), parts[1:]
        handler = self.handlers.get(command)
        if handler is None:
            print("Unknown command: %s. Type 'help' for usage." % command)
            return
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the shell alive on unexpected errors
            print("Error: %s" % exc)

    def _shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
        self.client.logout()

    # ------------------------------------------------------------ helpers

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")
        return self.client.session_id

    @staticmethod
    def _usage(text):
        print("Usage: " + text)

    # ------------------------------------------------------------ handlers

    def _help(self, args):
        print(HELP_TEXT)

    def _login(self, args):
        if len(args) != 2:
            self._usage("login <username> <password>")
            return
        if self.client.session_id:
            print("Already logged in as %s. Please logout first." % self.client.username)
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.client.login(session_id, username)
        print("Login successful.")

    def _logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.proxy.logout(self.client.session_id)
        self.client.logout()
        print("Logged out.")

    def _create(self, args):
        if len(args) != 2:
            self._usage("create <filename> <permission>")
            return
        session_id = self._require_login()
        self.proxy.create_file(session_id, args[0], args[1])
        print("File created successfully.")

    def _read(self, args):
        if len(args) != 1:
            self._usage("read <filename>")
            return
        self._require_login()
        name = args[0]
        content = self.client.read_file(name)
        print("--- Content of %s ---" % name)
        print(content)

    def _write(self, args):
        if len(args) < 2:
            self._usage('write <filename> "<content>"')
            return
        session_id = self._require_login()
        name = args[0]
        content = args[1] if len(args) == 2 else " ".join(args[1:])
        self.proxy.write_file(session_id, name, content)
        self.client.store_written(name, content)
        print("File written successfully.")

    def _delete(self, args):
        if len(args) != 1:
            self._usage("delete <filename>")
            return
        session_id = self._require_login()
        self.proxy.delete_file(session_id, args[0])
        self.client.invalidate(args[0])
        print("File deleted successfully.")

    def _search(self, args):
        if len(args) != 1:
            self._usage("search <keyword>")
            return
        session_id = self._require_login()
        keyword = args[0]
        local = self.client.search_cache(keyword)
        remote = self.proxy.search_files(session_id, keyword)
        print("Local cache matches:")
        if not local:
            print("  (none)")
        for name in local:
            print("  " + name)
        print("Storage server matches:")
        if not remote:
            print("  (none)")
        for item in remote:
            print("  %s (owner: %s) on: %s" % (item["name"], item["owner"], ", ".join(item["locations"])))

    def _ls(self, args):
        if len(args) > 1:
            self._usage("ls [username]")
            return
        session_id = self._require_login()
        owner = args[0] if args else self.client.username
        entries = self.proxy.list_files(session_id, owner)
        if not entries:
            print("No files found.")
            return
        print("Files of %s:" % owner)
        for entry in entries:
            replicas = ", ".join("%s=%s" % (s, st) for s, st in sorted(entry["replicas"].items()))
            print("  %s  [%s]  %d bytes  replicas: %s" % (
                entry["name"], entry["permission"], entry["size"], replicas))

    def _clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _integrity(self, args):
        session_id = self._require_login()
        results = self.proxy.check_integrity(session_id)
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = ", ".join("%s=%s" % (s, st) for s, st in sorted(item["replicas"].items()))
            line = "%s: %s | %s" % (item["file_id"], item["status"], replicas)
            if item["recovered"]:
                line += " | recovered: " + ", ".join(item["recovered"])
            print(line)
        print("Integrity check finished.")

    def _status(self, args):
        status = self.proxy.system_status()
        print("Active Sessions: %d / %d" % (status["active_sessions"], status["max_clients"]))
        if status["active_clients"]:
            print("Active clients:")
            for item in status["active_clients"]:
                print("  %s (%s)" % (item["client_id"], item["username"]))
        print("Storage servers:")
        for server, state in sorted(status["servers"].items()):
            print("  %s: %s" % (server, state))
        print("File distribution (%d files):" % status["file_count"])
        for server, count in sorted(status["distribution"].items()):
            print("  %s: %d replica(s)" % (server, count))
        total = self.client.cache_hits + self.client.cache_misses
        rate = (100.0 * self.client.cache_hits / total) if total else 0.0
        print("Local cache: %d / %d files, hit rate %.1f%%" % (
            len(self.client.cache_queue), self.client.cache_size, rate))

    def _config(self, args):
        config = load_system_config()
        print("Storage servers: %d" % len(config["storage_servers"]))
        print("Maximum clients: %d" % int(config["max_clients"]))
        print("Cache capacity limit: %d files" % int(config["cache_size"]))
        print("Operation timeout: %d seconds" % int(config["operation_timeout"]))

    def _init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def _cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System data cleaned up.")

    def _exit(self, args):
        self.running = False
        print("Goodbye.")
