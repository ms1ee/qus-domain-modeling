"""Command interpreter reading commands line by line from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (writable, readonly, private)
  read <filename>                    Read a file (local cache first)
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search files by name
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check integrity of all replicas
  status                             Show system and storage server status
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete all user data (configuration is kept)
  help                               Show this help
  exit                               Exit the system"""


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy or Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
            "login": self._cmd_login,
            "logout": self._cmd_logout,
            "create": self._cmd_create,
            "read": self._cmd_read,
            "write": self._cmd_write,
            "delete": self._cmd_delete,
            "search": self._cmd_search,
            "ls": self._cmd_ls,
            "clear-cache": self._cmd_clear_cache,
            "integrity": self._cmd_integrity,
            "status": self._cmd_status,
            "config": self._cmd_config,
            "init": self._cmd_init,
            "cleanup": self._cmd_cleanup,
            "help": self._cmd_help,
            "exit": self._cmd_exit,
        }

    # ----------------------------------------------------------------- utils
    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.")

    @staticmethod
    def _usage(text):
        raise FSError(f"Usage: {text}")

    # -------------------------------------------------------------- handlers
    def _cmd_login(self, params):
        if len(params) != 2:
            self._usage("login <username> <password>")
        if self.client.session_id:
            raise FSError(f"Already logged in as {self.client.username}. Please logout first.")
        session_id, message = self.proxy.login(params[0], params[1])
        if session_id is None:
            print(message)
            return
        self.client.session_id = session_id
        self.client.username = params[0]
        print(message)

    def _cmd_logout(self, params):
        self._require_login()
        print(self.proxy.logout(self.client.session_id))
        self.client.reset_session()

    def _cmd_create(self, params):
        if len(params) != 2:
            self._usage("create <filename> <permission>")
        self._require_login()
        print(self.proxy.create_file(self.client.session_id, params[0], params[1]))

    def _cmd_read(self, params):
        if len(params) != 1:
            self._usage("read <filename>")
        self._require_login()
        content = self.client.read_file(params[0])
        print(f"--- Content of {params[0]} ---")
        print(content)

    def _cmd_write(self, params):
        if len(params) < 2:
            self._usage('write <filename> "<content>"')
        self._require_login()
        content = " ".join(params[1:])
        print(self.client.write_file(params[0], content))

    def _cmd_delete(self, params):
        if len(params) != 1:
            self._usage("delete <filename>")
        self._require_login()
        print(self.client.delete_file(params[0]))

    def _cmd_search(self, params):
        if len(params) != 1:
            self._usage("search <keyword>")
        self._require_login()
        keyword = params[0]
        results = self.proxy.search_files(self.client.session_id, keyword)
        cached = [name for name in self.client.cache_queue if keyword.lower() in name.lower()]
        if results:
            print("Search results:")
            for line in results:
                print(f"  {line}")
        else:
            print("No files found.")
        if cached:
            print(f"Cached locally: {', '.join(cached)}")

    def _cmd_ls(self, params):
        if len(params) > 1:
            self._usage("ls [username]")
        self._require_login()
        owner = params[0] if params else None
        for line in self.proxy.list_files(self.client.session_id, owner):
            print(line)

    def _cmd_clear_cache(self, params):
        if params:
            self._usage("clear-cache")
        print(self.client.clear_cache())

    def _cmd_integrity(self, params):
        for line in self.proxy.integrity_check():
            print(line)

    def _cmd_status(self, params):
        for line in self.proxy.status():
            print(line)

    def _cmd_config(self, params):
        for line in self.proxy.config_summary():
            print(line)

    def _cmd_init(self, params):
        print(self.proxy.init_system())

    def _cmd_cleanup(self, params):
        print(self.proxy.cleanup_system())
        self.client.clear_cache()

    def _cmd_help(self, params):
        print(HELP_TEXT)

    def _cmd_exit(self, params):
        return False

    # ------------------------------------------------------------ dispatching
    def dispatch(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        line = line.strip()
        if not line or line.startswith("#"):
            return True
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        command = parts[0].lower()
        params = parts[1:]
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return True
        try:
            result = handler(params)
        except FSError as error:
            print(error.message)
            return True
        except OSError as error:
            print(f"System error: {error}")
            return True
        return result is not False

    def shutdown(self):
        """Log out and clean up client resources."""
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
            self.client.session_id = None
            self.client.username = None
        self.client.cleanup_resources()
        print("Goodbye.")

    def run(self, stream=None):
        stream = stream or sys.stdin
        try:
            for line in stream:
                if not self.dispatch(line):
                    break
        finally:
            self.shutdown()


def main():
    shell = Shell()
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        shell.shutdown()
