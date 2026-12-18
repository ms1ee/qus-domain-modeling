"""Command-line entry point for the simplified distributed file system.

Run as a script from the task root:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""

import os
import re
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import DFSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402


HELP_TEXT = """Available commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (writable, readonly, private)
  read <filename>                    Read a file (cache first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search files by name keyword
  ls [username]                      List files of a user (default: current user)
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity of all files
  status                             Show sessions, storage servers and distribution
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete user data (keeps config/)
  help                               Show this help
  exit                               Log out (if needed) and exit"""


def parse_write_arguments(text):
    """Parse the argument text of a write command into (file_name, content)."""
    usage = 'Usage: write <filename> "<content>"'
    match = re.match(r"^\s*(\S+)\s*(.*?)\s*$", text, re.DOTALL)
    if not match:
        raise DFSError(usage)
    file_name, raw = match.group(1), match.group(2)
    if raw == "":
        raise DFSError(usage)
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        raw = raw[1:-1]
    content = raw.replace('\\"', '"').replace("\\n", "\n")
    return file_name, content


class Shell:
    """Interprets command lines and drives the proxy and client."""

    def __init__(self, proxy=None, client=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = client if client is not None else Client(self.proxy)
        self.running = True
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
            "clear_cache": self._cmd_clear_cache,
            "integrity": self._cmd_integrity,
            "status": self._cmd_status,
            "config": self._cmd_config,
            "init": self._cmd_init,
            "cleanup": self._cmd_cleanup,
            "exit": self._cmd_exit,
        }

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        line = line.strip()
        if not line or line.startswith("#"):
            return self.running
        parts = line.split(None, 1)
        command = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return self.running
        try:
            handler(rest)
        except DFSError as exc:
            print(str(exc))
        except (OSError, ValueError) as exc:
            print(f"Error: {exc}")
        return self.running

    def shutdown(self):
        if self.client.is_logged_in:
            try:
                self.client.logout()
            except DFSError:
                pass

    # ----- command handlers -------------------------------------------------

    def _cmd_help(self, rest):
        print(HELP_TEXT)

    def _cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.is_logged_in:
            print("Already logged in. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def _cmd_logout(self, rest):
        if not self.client.is_logged_in:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logout successful.")

    def _cmd_create(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)

    def _cmd_write(self, rest):
        file_name, content = parse_write_arguments(rest)
        self.client.write_file(file_name, content)
        print("File written successfully.")

    def _cmd_delete(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword or len(keyword.split()) != 1:
            print("Usage: search <keyword>")
            return
        remote, cached = self.client.search_files(keyword)
        cached_set = set(cached)
        if not remote and not cached:
            print("No files found.")
            return
        for record in remote:
            locations = ",".join(record["locations"]) or "none"
            cache_flag = "yes" if record["file_name"] in cached_set else "no"
            print(f"{record['file_name']} | owner={record['owner_id']} | "
                  f"permission={record['permission']} | cached={cache_flag} | "
                  f"locations={locations}")
        remote_names = {r["file_name"] for r in remote}
        for name in cached:
            if name not in remote_names:
                print(f"{name} | cache only")

    def _cmd_ls(self, rest):
        owner = rest.strip() or None
        entries = self.client.list_files(owner)
        if not entries:
            print("No files found.")
            return
        for entry in entries:
            distribution = ", ".join(f"{sid}={st}" for sid, st in entry["distribution"].items())
            print(f"{entry['file_name']} | owner={entry['owner_id']} | "
                  f"permission={entry['permission']} | size={entry['size']} | {distribution}")

    def _cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, rest):
        results = self.client.integrity_check()
        if not results:
            print("No files to check.")
            return
        print("Integrity check results:")
        for result in results:
            replicas = ", ".join(f"{sid}={st}" for sid, st in result["replicas"].items())
            print(f"{result['file_id']}: {result['status']} | {replicas}")

    def _cmd_status(self, rest):
        status = self.proxy.status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage Servers:")
        for server in status["storage_servers"]:
            print(f"  {server['server_id']}: {server['status']} "
                  f"(replicas stored: {server['file_count']})")
        print("File Distribution:")
        if not status["files"]:
            print("  No files stored.")
        for item in status["files"]:
            distribution = ", ".join(f"{sid}={st}" for sid, st in item["distribution"].items())
            print(f"  {item['file_id']}: {distribution}")

    def _cmd_config(self, rest):
        config = self.proxy.get_config()
        print(f"Storage server count: {config['storage_server_count']}")
        print(f"Maximum clients: {config['max_clients']}")
        print(f"Cache capacity: {config['cache_size']} files")
        print(f"Operation timeout: {config['operation_timeout']} seconds")

    def _cmd_init(self, rest):
        print(self.proxy.init_system())

    def _cmd_cleanup(self, rest):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def _cmd_exit(self, rest):
        if self.client.is_logged_in:
            try:
                self.client.logout()
            except DFSError:
                pass
        self.running = False
        print("Goodbye.")


def main():
    shell = Shell()
    try:
        for line in sys.stdin:
            if not shell.execute(line):
                break
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
