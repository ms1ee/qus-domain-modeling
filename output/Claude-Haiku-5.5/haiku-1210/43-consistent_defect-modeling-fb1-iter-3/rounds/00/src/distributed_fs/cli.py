"""Interactive command shell reading commands line by line from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>        permission: writable | readonly | private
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
  exit"""


class Shell:
    def __init__(self, proxy=None, stdin=None, stdout=None):
        self.proxy = proxy or Proxy()
        self.client = None
        self.stdin = stdin if stdin is not None else sys.stdin
        self.out = stdout if stdout is not None else sys.stdout

    def println(self, text=""):
        self.out.write(text + "\n")
        self.out.flush()

    def run(self):
        for raw in self.stdin:
            line = raw.strip()
            if not line:
                continue
            try:
                if self.execute(line):
                    break
            except DFSError as error:
                self.println(str(error))
            except OSError as error:
                self.println(f"Error: {error}")
        if self.client is not None:
            self._logout()

    def execute(self, line):
        """Run one command. Returns True when the shell should exit."""
        try:
            parts = shlex.split(line)
        except ValueError:
            self.println("Invalid command syntax.")
            return False
        if not parts:
            return False
        command, args = parts[0].lower(), parts[1:]
        handlers = {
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
        handler = handlers.get(command)
        if handler is None:
            self.println(f"Unknown command: {command}")
            return False
        return bool(handler(args))

    def _login_required(self):
        if self.client is None or not self.client.session_id:
            raise DFSError("Please login first.")
        return self.client

    def _logout(self):
        if self.client is not None:
            self.client.logout()
            self.client = None

    # ----- session commands ---------------------------------------------
    def _cmd_login(self, args):
        if len(args) != 2:
            self.println("Usage: login <username> <password>")
            return False
        if self.client is not None and self.client.session_id:
            self.println("Already logged in. Please logout first.")
            return False
        client = Client(self.proxy)
        try:
            message = client.login(args[0], args[1])
        except DFSError as error:
            client.logout()
            self.println(str(error))
            return False
        self.client = client
        self.println(message)
        return False

    def _cmd_logout(self, args):
        if self.client is None:
            self.println("Not logged in.")
            return False
        self._logout()
        self.println("Logged out.")
        return False

    # ----- file commands --------------------------------------------------
    def _cmd_create(self, args):
        if len(args) != 2:
            self.println("Usage: create <filename> <permission>")
            return False
        self._login_required().create_file(args[0], args[1])
        self.println("File created successfully.")
        return False

    def _cmd_read(self, args):
        if len(args) != 1:
            self.println("Usage: read <filename>")
            return False
        content = self._login_required().read_file(args[0])
        self.println(f"--- Content of {args[0]} ---")
        self.out.write(content)
        if not content.endswith("\n"):
            self.out.write("\n")
        self.out.flush()
        return False

    def _cmd_write(self, args):
        if len(args) < 2:
            self.println('Usage: write <filename> "<content>"')
            return False
        content = " ".join(args[1:])
        self._login_required().write_file(args[0], content)
        self.println("File written successfully.")
        return False

    def _cmd_delete(self, args):
        if len(args) != 1:
            self.println("Usage: delete <filename>")
            return False
        self._login_required().delete_file(args[0])
        self.println("File deleted successfully.")
        return False

    def _cmd_search(self, args):
        if len(args) != 1:
            self.println("Usage: search <keyword>")
            return False
        local, remote = self._login_required().search(args[0])
        if not local and not remote:
            self.println("No files found.")
            return False
        for name in local:
            self.println(f"[cache] {name}")
        for item in remote:
            self.println(f"[storage] {item['identifier']} (servers: {', '.join(item['locations']) or 'none'})")
        return False

    def _cmd_ls(self, args):
        if len(args) > 1:
            self.println("Usage: ls [username]")
            return False
        files = self._login_required().list_files(args[0] if args else None)
        if not files:
            self.println("No files found.")
            return False
        for item in files:
            replicas = ",".join(item["replicas"]) or "none"
            self.println(f"{item['file_name']}  owner={item['owner']}  permission={item['permission']}  "
                         f"size={item['size']}  replicas={replicas}")
        return False

    def _cmd_clear_cache(self, args):
        if self.client is not None:
            self.client.clear_cache()
        self.println("Cache cleared.")
        return False

    # ----- system commands -----------------------------------------------
    def _cmd_integrity(self, args):
        for line in self.proxy.integrity_check():
            self.println(line)
        return False

    def _cmd_status(self, args):
        status = self.proxy.status()
        self.println(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        self.println("Storage servers:")
        for server, state in status["servers"].items():
            self.println(f"  {server}: {state}")
        self.println("File distribution:")
        if not status["distribution"]:
            self.println("  (no files)")
        for identifier, locations in status["distribution"].items():
            self.println(f"  {identifier}: {', '.join(locations) or 'none'}")
        return False

    def _cmd_config(self, args):
        config = self.proxy.config()
        servers = config.get("storage_servers", [])
        self.println(f"Storage server count: {len(servers)} ({', '.join(servers)})")
        self.println(f"Maximum client count: {config.get('max_clients')}")
        self.println(f"Cache capacity limit: {config.get('cache_size')}")
        self.println(f"Operation timeout threshold (seconds): {config.get('operation_timeout')}")
        return False

    def _cmd_init(self, args):
        self.println(self.proxy.initialize())
        return False

    def _cmd_cleanup(self, args):
        self.println(self.proxy.cleanup())
        return False

    def _cmd_help(self, args):
        self.println(HELP_TEXT)
        return False

    def _cmd_exit(self, args):
        if self.client is not None:
            self._logout()
        self.println("Goodbye.")
        return True


def main():
    try:
        Shell().run()
    except KeyboardInterrupt:
        pass
    return 0
