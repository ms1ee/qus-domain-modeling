"""Command-line interface: reads commands line by line from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  init                              Initialize the system directories and configuration
  login <username> <password>       Log in
  logout                            Log out
  create <filename> <permission>    Create a file (full, writable, readonly, private)
  read <filename>                   Read a file
  write <filename> "<content>"      Write content to a file
  delete <filename>                 Delete a file
  search <keyword>                  Search cache and storage servers
  ls                                List your files and their distribution
  clear-cache                       Clear the local cache
  integrity                         Check data integrity of all files
  status                            Show system status
  config                            Show system configuration
  cleanup                           Delete all user data (keeps config/)
  help                              Show this help
  exit                              Exit the system"""

USAGE = {
    "login": "Usage: login <username> <password>",
    "create": "Usage: create <filename> <permission>",
    "read": "Usage: read <filename>",
    "write": 'Usage: write <filename> "<content>"',
    "delete": "Usage: delete <filename>",
    "search": "Usage: search <keyword>",
}


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = None
        self.commands = {
            "init": self._cmd_init,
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
            "cleanup": self._cmd_cleanup,
            "help": self._cmd_help,
        }

    # ------------------------------------------------------------ helpers
    def _need_client(self):
        if self.client is None or not self.client.session_id:
            raise FSError("Please login first.")
        return self.client

    @staticmethod
    def _expect(args, count, command):
        if len(args) != count:
            raise FSError(USAGE[command])

    # ----------------------------------------------------------- commands
    def _cmd_init(self, args):
        print(self.proxy.initialize())

    def _cmd_login(self, args):
        self._expect(args, 2, "login")
        if self.client is not None and self.client.session_id:
            raise FSError(f"Already logged in as {self.client.username}. Please logout first.")
        client = Client(self.proxy)
        client.login(args[0], args[1])
        self.client = client
        print(f"Login successful. Welcome, {args[0]}.")

    def _cmd_logout(self, args):
        client = self._need_client()
        client.logout()
        self.client = None
        print("Logged out.")

    def _cmd_create(self, args):
        self._expect(args, 2, "create")
        client = self._need_client()
        client.create_file(args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, args):
        self._expect(args, 1, "read")
        client = self._need_client()
        print(client.read_file(args[0]))

    def _cmd_write(self, args):
        if len(args) < 2:
            raise FSError(USAGE["write"])
        client = self._need_client()
        content = " ".join(args[1:])
        client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        self._expect(args, 1, "delete")
        client = self._need_client()
        client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        self._expect(args, 1, "search")
        client = self._need_client()
        result = client.search_files(args[0])
        if not result["cache"] and not result["servers"]:
            print("No files found.")
            return
        for name in result["cache"]:
            print(f"[cache] {name}")
        for item in result["servers"]:
            print(f"[server] {item['file_id']} owner={item['owner']} "
                  f"permission={item['permission']} locations={', '.join(item['locations'])}")

    def _cmd_ls(self, args):
        client = self._need_client()
        files = client.list_files()
        if not files:
            print("No files.")
            return
        for item in files:
            replicas = ", ".join(item["replicas"]) if item["replicas"] else "none"
            print(f"{item['name']}\towner={item['owner']}\tpermission={item['permission']}"
                  f"\tsize={item['size']}\treplicas={replicas}")

    def _cmd_clear_cache(self, args):
        client = self._need_client()
        client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = ", ".join(f"{s}={st}" for s, st in item["replicas"].items())
            print(f"{item['file_id']}: {item['status']} ({replicas})")

    def _cmd_status(self, args):
        info = self.proxy.status()
        clients = info["active_clients"]
        print(f"Active clients: {len(clients)}/{info['max_clients']}")
        for item in clients:
            print(f"  {item['username']} ({item['client_id']}) logged in at {item['login_time']}")
        print("Storage servers:")
        for name, state in info["storage_servers"].items():
            print(f"  {name}: {state}")
        print("File distribution:")
        if not info["file_distribution"]:
            print("  (no files)")
        for file_id, locations in info["file_distribution"].items():
            print(f"  {file_id}: {', '.join(locations) if locations else 'none'}")

    def _cmd_config(self, args):
        for key, value in self.proxy.config().items():
            print(f"{key}: {value}")

    def _cmd_cleanup(self, args):
        print(self.proxy.cleanup())
        self.client = None

    def _cmd_help(self, args):
        print(HELP_TEXT)

    # --------------------------------------------------------------- loop
    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        if not parts:
            return True
        command, args = parts[0].lower(), parts[1:]
        if command == "exit":
            return False
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}")
            return True
        try:
            handler(args)
        except FSError as error:
            print(str(error))
        except OSError as error:
            print(f"System error: {error}")
        return True

    def run(self, stream):
        try:
            for raw in stream:
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
                sys.stdout.flush()
        finally:
            self.shutdown()

    def shutdown(self):
        if self.client is not None and self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass
        self.client = None


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0
