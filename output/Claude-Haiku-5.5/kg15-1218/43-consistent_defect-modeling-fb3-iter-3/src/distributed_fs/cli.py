import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: writable | readonly | private | full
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

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Not logged in. Please login first.")

    def run(self, stream=None):
        stream = stream or sys.stdin
        try:
            while self.running:
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                self.execute(line)
                sys.stdout.flush()
        finally:
            self.shutdown()
        return 0

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax: unbalanced quotes.")
            return
        if not tokens:
            return
        handler = self.handlers.get(tokens[0].lower())
        if handler is None:
            print(f"Unknown command: {tokens[0]}. Type 'help' for usage.")
            return
        try:
            handler(tokens[1:])
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")

    def shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
        self.client.detach()
        self.client.release()

    # ----- commands -----------------------------------------------------

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.client.attach(session_id, username)
        print("Login successful.")

    def cmd_logout(self, args):
        self._require_login()
        self.proxy.logout(self.client.session_id)
        self.client.detach()
        print("Logged out.")

    def cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.proxy.create_file(self.client.session_id, args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = args[1] if len(args) == 2 else " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        keyword = args[0]
        cached = self.client.search_cache(keyword)
        stored = self.proxy.search(self.client.session_id, keyword)
        if not cached and not stored:
            print("No matching files found.")
            return
        if cached:
            print("Local cache matches:")
            for name in cached:
                print(f"  {name}")
        if stored:
            print("Storage server matches:")
            for line in stored:
                print(f"  {line}")

    def cmd_ls(self, args):
        self._require_login()
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        owner = args[0] if args else None
        lines = self.proxy.list_files(self.client.session_id, owner)
        print(f"Files of {owner or self.client.username}:")
        if not lines:
            print("  No files found.")
        for line in lines:
            print(f"  {line}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        self._require_login()
        lines = self.proxy.integrity(self.client.session_id)
        if not lines:
            print("No files to check.")
        for line in lines:
            print(line)
        print("Integrity check completed.")

    def cmd_status(self, args):
        for line in self.proxy.status():
            print(line)

    def cmd_config(self, args):
        for line in self.proxy.config_summary():
            print(line)

    def cmd_init(self, args):
        self.proxy.init_system()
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
    return shell.run()
