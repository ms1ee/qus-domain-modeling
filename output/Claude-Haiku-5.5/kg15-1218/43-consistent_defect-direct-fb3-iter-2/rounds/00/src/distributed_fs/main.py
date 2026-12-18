"""Command-line entry point.

Run as a script from the task root:
    python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""

import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)
# Remove the package directory from sys.path so its modules cannot shadow
# standard library modules, then make src/ importable.
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != _HERE]
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: writable | readonly | private | shared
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
        }

    # ----- helpers -----

    def _require_client(self):
        if self.client is None:
            print("Please login first.")
            return None
        return self.client

    def _logout_quietly(self):
        if self.client is None:
            return
        try:
            self.proxy.logout(self.client.session_id)
        except FSError:
            pass
        self.client.close()
        self.client = None

    # ----- dispatch -----

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        line = line.strip()
        if not line:
            return True
        parts = line.split(None, 1)
        command = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ""
        if command in ("exit", "quit"):
            self._logout_quietly()
            print("Goodbye.")
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True
        try:
            handler(rest)
        except FSError as exc:
            print(exc.message)
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
        return True

    def run(self, stream):
        interactive = stream is sys.stdin and sys.stdin.isatty()
        if interactive:
            print("Distributed File System. Type 'help' for commands.")
        while True:
            if interactive:
                print("> ", end="", flush=True)
            line = stream.readline()
            if line == "":
                break
            if not self.execute(line):
                return
        self._logout_quietly()

    # ----- commands -----

    def cmd_help(self, rest):
        print(HELP_TEXT)

    def cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client is not None:
            print("Already logged in. Please logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        client = Client(self.proxy)
        client.session_id = session_id
        client.username = username
        self.client = client
        print("Login successful.")

    def cmd_logout(self, rest):
        if self.client is None:
            print("Not logged in.")
            return
        self.proxy.logout(self.client.session_id)
        self.client.close()
        self.client = None
        print("Logout successful.")

    def cmd_create(self, rest):
        args = rest.split()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        client = self._require_client()
        if client is None:
            return
        client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        client = self._require_client()
        if client is None:
            return
        content = client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, rest):
        match = re.match(r'^(\S+)\s+(.*)$', rest.strip(), re.DOTALL)
        if not match:
            print('Usage: write <filename> "<content>"')
            return
        client = self._require_client()
        if client is None:
            return
        file_name = match.group(1)
        raw = match.group(2).strip()
        if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
            raw = raw[1:-1]
        content = raw.replace("\\n", "\n")
        client.write_file(file_name, content)
        print("File written successfully.")

    def cmd_delete(self, rest):
        args = rest.split()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        client = self._require_client()
        if client is None:
            return
        client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, rest):
        keyword = rest.strip()
        if not keyword:
            print("Usage: search <keyword>")
            return
        client = self._require_client()
        if client is None:
            return
        local, remote = client.search(keyword)
        if not local and not remote:
            print("No files found.")
            return
        print(f"Search results for '{keyword}':")
        for name in local:
            print(f"  [cache] {name}")
        for item in remote:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['name']} (owner: {item['owner']}) locations: {locations}")

    def cmd_ls(self, rest):
        client = self._require_client()
        if client is None:
            return
        owner = rest.strip() or None
        files = self.proxy.list_files(client.session_id, owner)
        if not files:
            print("No files found.")
            return
        for item in files:
            locations = ", ".join(item["locations"]) or "none"
            print(f"{item['name']} | owner={item['owner']} | permission={item['permission']} "
                  f"| size={item['size']} | locations={locations}")

    def cmd_clear_cache(self, rest):
        client = self._require_client()
        if client is None:
            return
        client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        client = self._require_client()
        if client is None:
            return
        report = self.proxy.integrity_check(client.session_id)
        if not report:
            print("No files to check.")
            return
        consistent_count = 0
        for item in report:
            replicas = " ".join(f"{server}={status}" for server, status in item["replicas"].items())
            state = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            if item["consistent"]:
                consistent_count += 1
            print(f"{item['file_id']}: {state} | {replicas}")
        print(f"Integrity check complete: {consistent_count} / {len(report)} files consistent.")

    def cmd_status(self, rest):
        status = self.proxy.system_status()
        print(f"Active Sessions: {len(status['sessions'])} / {status['max_clients']}")
        for session in status["sessions"]:
            print(f"  {session['client_id']}: {session['username']} ({session['status']})")
        print("Storage Servers:")
        for name, state in status["servers"].items():
            print(f"  {name}: {state}")
        print("File Distribution:")
        if not status["files"]:
            print("  (no files)")
        for file_id, locations in status["files"].items():
            print(f"  {file_id}: {', '.join(locations) or 'none'}")

    def cmd_config(self, rest):
        info = self.proxy.config_info()
        print("System Configuration:")
        print(f"  Storage servers: {info['storage_servers']}")
        print(f"  Maximum clients: {info['max_clients']}")
        print(f"  Cache capacity limit: {info['cache_size']} files")
        print(f"  Operation timeout threshold: {info['operation_timeout']} seconds")

    def cmd_init(self, rest):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, rest):
        if self.client is not None:
            self.client.clear_cache()
        self.proxy.cleanup_system()
        print("System cleaned up.")


def main():
    shell = Shell()
    try:
        shell.run(sys.stdin)
    except KeyboardInterrupt:
        print()
        shell._logout_quietly()
    return 0


if __name__ == "__main__":
    sys.exit(main())
