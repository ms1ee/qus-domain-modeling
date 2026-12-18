"""Interactive command-line interface reading commands from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>      log in as a user
  logout                           log out the current user
  create <filename> <permission>   create a file (full, writable, readonly, private)
  read <filename>                  read a file
  write <filename> "<content>"     write text content to a file
  delete <filename>                delete a file
  search <keyword>                 search local cache and storage servers
  ls [username]                    list files and their distribution status
  clear-cache                      clear the local cache
  integrity                        check data integrity of all files
  status                           show active clients, servers and file distribution
  config                           show system configuration
  init                             initialize system directories
  cleanup                          delete user data (config/ is preserved)
  logout                           log out
  help                             show this help
  exit                             log out and exit"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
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
            "integrity": self.cmd_integrity,
            "status": self.cmd_status,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
            "help": self.cmd_help,
            "exit": self.cmd_exit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        try:
            while True:
                if interactive:
                    sys.stdout.write(f"{self.client.username or 'guest'}> ")
                    sys.stdout.flush()
                line = stream.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                if self.execute(line) is False:
                    break
                sys.stdout.flush()
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    def shutdown(self):
        if self.client.session_id is not None:
            self.client.logout()

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax. Check quotes.")
            return True
        if not tokens:
            return True
        name = tokens[0].lower()
        args = tokens[1:]
        handler = self.handlers.get(name)
        if handler is None:
            print(f"Unknown command: {name}. Type 'help' for usage.")
            return True
        try:
            result = handler(args)
        except FSError as exc:
            print(str(exc))
            return True
        except OSError as exc:
            print(f"System error: {exc}")
            return True
        return result is not False

    def _require_login(self):
        if self.client.session_id is None:
            print("Please login first.")
            return False
        return True

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}.")

    def cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def cmd_create(self, args):
        if not self._require_login():
            return
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        print(self.client.create_file(args[0], args[1]))

    def cmd_read(self, args):
        if not self._require_login():
            return
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        print(self.client.read_file(args[0]))

    def cmd_write(self, args):
        if not self._require_login():
            return
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def cmd_delete(self, args):
        if not self._require_login():
            return
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        print(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if not self._require_login():
            return
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        keyword = args[0]
        results = self.proxy.search(self.client.session_id, keyword)
        cached = self.client.search_cache(keyword)
        if not results and not cached:
            print("No files found.")
            return
        for name in cached:
            print(f"[cache] {name}")
        for item in results:
            print(f"[storage] {item['name']} owner={item['owner']} "
                  f"permission={item['permission']} "
                  f"locations={','.join(item['locations'])}")

    def cmd_ls(self, args):
        if not self._require_login():
            return
        target = args[0] if args else None
        entries = self.proxy.list_files(self.client.session_id, target)
        if not entries:
            print("No files found.")
            return
        for entry in entries:
            replicas = ", ".join(f"{sid}={state}" for sid, state in sorted(entry["replicas"].items()))
            print(f"{entry['name']}  owner={entry['owner']}  permission={entry['permission']}"
                  f"  size={entry['size']}  replicas: {replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        report = self.proxy.integrity()
        if not report:
            print("No files to check.")
            return
        print("Integrity check:")
        for item in report:
            replicas = ", ".join(f"{sid}={state}" for sid, state in sorted(item["replicas"].items()))
            print(f"  {item['file_id']}: {item['status']} ({replicas})")
        print("Integrity check completed.")

    def cmd_status(self, args):
        status = self.proxy.status()
        print(f"Active clients: {len(status['active_clients'])}/{status['max_clients']}")
        for client in status["active_clients"]:
            print(f"  {client['client_id']} user={client['username']} since={client['login_time']}")
        print("Storage servers:")
        for server_id, state in sorted(status["servers"].items()):
            print(f"  {server_id}: {state}")
        print("File distribution:")
        for server_id, count in sorted(status["distribution"].items()):
            print(f"  {server_id}: {count} file(s)")

    def cmd_config(self, args):
        config = self.proxy.config_view()
        print(f"Storage servers: {config['storage_servers']}")
        print(f"Maximum clients: {config['max_clients']}")
        print(f"Cache capacity limit: {config['cache_capacity']} files")
        print(f"Operation timeout: {config['operation_timeout']} seconds")
        print(f"Maximum file size: {config['max_file_size']} bytes")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup())
        self.client.cache_queue.clear()

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        print("Goodbye.")
        return False


def main():
    Shell().run(sys.stdin)
