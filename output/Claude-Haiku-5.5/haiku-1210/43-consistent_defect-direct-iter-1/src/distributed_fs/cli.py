"""Command-line interface reading commands from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out
  create <filename> <permission>     Create a file (writable, readonly, private, shared)
  read <filename>                    Read a file
  write <filename> "<content>"       Write a file
  delete <filename>                  Delete a file
  search <keyword>                   Search files (local cache and storage servers)
  ls [username]                      List files of a user with distribution status
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all replicas
  status                             Show active sessions, server status and distribution
  config                             Show system configuration
  init                               Initialize the directory structure
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


class Shell:
    """Reads and executes commands line by line."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
            "help": self._cmd_help,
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
        }

    def run(self, stream=None):
        stream = stream or sys.stdin
        while True:
            line = stream.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not self.execute(line):
                break
        self.shutdown()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            parts = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            return True
        if not parts:
            return True
        command, args = parts[0].lower(), parts[1:]
        if command in ("exit", "quit"):
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(exc)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def shutdown(self):
        """Clean up on exit: log out if needed and remove local temporary files."""
        try:
            if self.client.session_id:
                self.client.logout()
            else:
                self.client.cleanup()
        except (FSError, OSError):
            pass

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Not logged in. Use: login <username> <password>")

    # ----- handlers ------------------------------------------------------

    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            self.client.logout()
        try:
            self.client.login(args[0], args[1])
        except FSError as exc:
            print(exc)
            return
        print("Login successful.")

    def _cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def _cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def _cmd_write(self, args):
        self._require_login()
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        keyword = args[0]
        local = [name for name in self.client.cache_queue if keyword.lower() in name.lower()]
        remote = self.proxy.search(self.client.session_id, keyword)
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
                servers = ", ".join(item["servers"]) if item["servers"] else "none"
                print(f"  {item['file_id']} (owner: {item['owner']}) -> servers: {servers}")

    def _cmd_ls(self, args):
        self._require_login()
        owner = args[0] if args else self.client.username
        files = self.proxy.list_files(self.client.session_id, owner)
        if not files:
            print(f"No files found for {owner}.")
            return
        print(f"Files of {owner}:")
        for item in files:
            replicas = ", ".join(f"{s}={st}" for s, st in item["replicas"].items())
            print(f"  {item['name']}  permission={item['permission']}  size={item['size']} bytes  [{replicas}]")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        lines = self.proxy.integrity()
        if not lines:
            print("No files to check.")
            return
        for line in lines:
            print(line)

    def _cmd_status(self, args):
        info = self.proxy.status()
        print(f"Active Sessions: {info['active_sessions']} / {info['max_clients']}")
        print("Storage Servers:")
        for server, state in info["servers"].items():
            print(f"  {server}: {state}")
        print("File Distribution:")
        if not info["distribution"]:
            print("  (no files)")
        for file_id, replicas in info["distribution"].items():
            details = ", ".join(f"{s}={st}" for s, st in replicas.items())
            print(f"  {file_id}: {details}")

    def _cmd_config(self, args):
        config = self.proxy.config()
        print("System Configuration:")
        print(f"  Storage servers: {len(config['storage_servers'])}")
        print(f"  Maximum clients: {config['max_clients']}")
        print(f"  Cache capacity limit: {config['cache_size']} files")
        print(f"  Operation timeout threshold: {config['operation_timeout']} seconds")

    def _cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")


def main():
    shell = Shell()
    print("Distributed File System ready. Type 'help' for commands.")
    shell.run()


if __name__ == "__main__":
    main()
