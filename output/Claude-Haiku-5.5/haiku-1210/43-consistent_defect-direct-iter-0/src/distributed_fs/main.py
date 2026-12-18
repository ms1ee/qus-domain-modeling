"""Command-line entry point of the distributed file system.

Run as a script from the task root:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""
import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out the current user
  create <filename> <permission>     Create a file (writable, readonly, private, full)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica consistency
  status                             Show sessions, storage servers and distribution
  config                             Show system configuration
  init                               Initialize the directory structure
  cleanup                            Delete user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = None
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
    def _logged_in(self):
        return self.client is not None and self.client.session_id is not None

    def _require_login(self):
        if not self._logged_in():
            raise FSError("Please login first.")

    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self.shutdown()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError as error:
            print(f"Invalid command syntax: {error}")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            result = handler(args)
        except FSError as error:
            print(error.message)
            return True
        except OSError as error:
            print(f"System error: {error}")
            return True
        return result is not False

    def shutdown(self):
        if self.client is not None:
            try:
                self.client.logout()
            except (FSError, OSError):
                pass
            self.client = None

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self._logged_in():
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        client = Client(self.proxy)
        try:
            client.login(args[0], args[1])
        except FSError as error:
            client.close()
            print(error.message)
            return
        self.client = client
        print("Login successful.")

    def cmd_logout(self, args):
        self._require_login()
        self.client.logout()
        self.client = None
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        print(self.client.create_file(args[0], args[1]))

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        content = " ".join(args[1:])
        print(self.client.write_file(args[0], content))

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        print(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        local = self.client.search_cache(args[0])
        remote = self.client.search_files(args[0])
        if not local and not remote:
            print("No files found.")
            return
        if local:
            print("Local cache matches:")
            for name in local:
                print(f"  {name}")
        if remote:
            print("Storage server matches:")
            for item in remote:
                replicas = ", ".join(item["replicas"]) or "none"
                print(f"  {item['owner']}/{item['name']}  permission={item['permission']}  replicas={replicas}")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        files = self.client.list_files(args[0] if args else None)
        if not files:
            print("No files found.")
            return
        for item in files:
            replicas = ", ".join(item["replicas"]) or "none"
            print(f"{item['name']}  owner={item['owner']}  permission={item['permission']}  replicas={replicas}")

    def cmd_clear_cache(self, args):
        self._require_login()
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        print("Integrity check results:")
        issues = 0
        for item in results:
            line = f"  {item['owner']}/{item['name']}: {item['status']} (replicas {item['replicas']})"
            if item["repaired"]:
                line += f" repaired on {', '.join(item['repaired'])}"
            if item["status"] != "consistent":
                issues += 1
            print(line)
        print(f"Checked {len(results)} file(s), {issues} issue(s) found.")

    def cmd_status(self, args):
        info = self.proxy.status()
        print(f"Active Sessions: {info['active_sessions']} / {info['max_clients']}")
        print("Storage Servers:")
        for name, state in info["servers"].items():
            print(f"  {name}: {state}")
        print("File Distribution:")
        if not info["distribution"]:
            print("  No files stored.")
        for file_id, replicas in info["distribution"].items():
            print(f"  {file_id}: {', '.join(replicas) or 'none'}")

    def cmd_config(self, args):
        config = self.proxy.system_config
        print(f"Storage servers: {len(config['storage_servers'])}")
        print(f"Maximum clients: {config['max_clients']}")
        print(f"Cache capacity limit: {config['cache_size']} files")
        print(f"Operation timeout: {config['operation_timeout']} seconds")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup_system())

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        print("Goodbye.")
        return False


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
