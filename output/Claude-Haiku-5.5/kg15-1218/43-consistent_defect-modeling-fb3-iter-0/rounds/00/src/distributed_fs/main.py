"""Command-line entry point.

Run from the task root as:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""
import os
import shlex
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)
# Avoid shadowing standard modules with files of the package directory.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _PACKAGE_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import DFSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: writable | readonly | private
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


def parse_command(line):
    """Split an input line into (command, arguments)."""
    line = line.strip()
    if not line:
        return None, []
    parts = line.split(None, 2)
    command = parts[0].lower()
    if command == "write":
        if len(parts) < 2:
            return command, []
        content = parts[2].strip() if len(parts) > 2 else ""
        if len(content) >= 2 and content[0] == content[-1] and content[0] in "\"'":
            content = content[1:-1]
        return command, [parts[1], content]
    try:
        tokens = shlex.split(line)
    except ValueError:
        tokens = line.split()
    return tokens[0].lower(), tokens[1:]


class Shell:
    """Executes commands for a single client process."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = None

    def _session_id(self):
        if self.client is None or not self.client.session_id:
            raise DFSError("Please login first.")
        return self.client.session_id

    def _end_session(self):
        if self.client is None:
            return
        try:
            self.proxy.logout(self.client.session_id)
        except DFSError:
            pass
        self.client.close()
        self.client = None

    def shutdown(self):
        self._end_session()

    def execute(self, line):
        """Execute one command. Returns True when the shell should exit."""
        command, args = parse_command(line)
        if command is None:
            return False
        if command in ("exit", "quit"):
            self.shutdown()
            return True
        if command == "login":
            self.cmd_login(args)
        elif command == "logout":
            self.cmd_logout()
        elif command == "create":
            self.cmd_create(args)
        elif command == "read":
            self.cmd_read(args)
        elif command == "write":
            self.cmd_write(args)
        elif command == "delete":
            self.cmd_delete(args)
        elif command == "search":
            self.cmd_search(args)
        elif command == "ls":
            self.cmd_ls(args)
        elif command == "clear-cache":
            self.cmd_clear_cache()
        elif command == "integrity":
            self.cmd_integrity()
        elif command == "status":
            self.cmd_status()
        elif command == "config":
            self.cmd_config()
        elif command == "init":
            self.proxy.init_system()
            print("System initialized.")
        elif command == "cleanup":
            self.cmd_cleanup()
        elif command == "help":
            print(HELP_TEXT)
        else:
            print(f"Unknown command: {command}")
        return False

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        username, password = args
        self._end_session()
        client = Client(self.proxy)
        try:
            session_id = self.proxy.login(username, password, client.client_id)
        except DFSError as exc:
            client.close()
            print(exc)
            return
        client.session_id = session_id
        client.username = username
        self.client = client
        print("Login successful.")

    def cmd_logout(self):
        if self.client is None:
            print("Not logged in.")
            return
        self._end_session()
        print("Logged out.")

    def cmd_create(self, args):
        if not 1 <= len(args) <= 2:
            print("Usage: create <filename> <permission>")
            return
        permission = args[1] if len(args) == 2 else "writable"
        session_id = self._session_id()
        self.proxy.create_file(session_id, args[0], permission)
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._session_id()
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) != 2:
            print('Usage: write <filename> "<content>"')
            return
        name, content = args
        session_id = self._session_id()
        self.proxy.write_file(session_id, name, content)
        self.client.update_cache(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        name = args[0]
        session_id = self._session_id()
        self.proxy.delete_file(session_id, name)
        self.client.invalidate(name)
        print("File deleted successfully.")

    def cmd_search(self, args):
        if not args:
            print("Usage: search <keyword>")
            return
        keyword = " ".join(args)
        session_id = self._session_id()
        cached = self.client.search_cache(keyword)
        print("Local cache matches:")
        for name in cached:
            print(f"  {name}")
        if not cached:
            print("  (none)")
        results = self.proxy.search_files(session_id, keyword)
        print("Storage server matches:")
        for item in results:
            access = "allowed" if item["accessible"] else "denied"
            print(f"  {item['file']} owner={item['owner']} "
                  f"servers={', '.join(item['locations'])} access={access}")
        if not results:
            print("  (none)")

    def cmd_ls(self, args):
        session_id = self._session_id()
        owner = args[0] if args else None
        entries = self.proxy.list_files(session_id, owner)
        if not entries:
            print("No files found.")
            return
        for entry in entries:
            print(f"{entry['file']} | owner={entry['owner']} | permission={entry['permission']} | "
                  f"size={entry['size']} bytes | replicas={', '.join(entry['locations'])}")

    def cmd_clear_cache(self):
        if self.client is not None:
            self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self):
        report = self.proxy.integrity_check()
        if not report:
            print("No files found.")
            return
        inconsistent = 0
        for item in report:
            replicas = ", ".join(f"{s}: {state}" for s, state in sorted(item["replicas"].items()))
            status = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            if item["repaired"]:
                status += " (REPAIRED)"
            if not item["consistent"]:
                inconsistent += 1
            print(f"{item['file']}: {status} [{replicas}]")
        print(f"Integrity check complete: {len(report)} file(s), {inconsistent} inconsistent.")

    def cmd_status(self):
        info = self.proxy.status()
        print(f"Active Sessions: {info['active_sessions']} / {info['max_clients']}")
        print("Storage Servers:")
        for name, state in sorted(info["storage_servers"].items()):
            print(f"  {name}: {state}")
        print("File Distribution:")
        if not info["file_distribution"]:
            print("  (no files)")
        for file_id, locations in info["file_distribution"].items():
            print(f"  {file_id}: {', '.join(locations)}")

    def cmd_config(self):
        cfg = self.proxy.system_config
        print(f"Storage servers: {cfg.get('storage_server_count')}")
        print(f"Max clients: {cfg.get('max_clients')}")
        print(f"Cache capacity limit: {cfg.get('cache_size')}")
        print(f"Operation timeout: {cfg.get('operation_timeout')} seconds")

    def cmd_cleanup(self):
        self.proxy.cleanup_system()
        if self.client is not None:
            self.client.clear_cache()
        print("System cleaned up.")


def main():
    shell = Shell()
    try:
        for raw in sys.stdin:
            line = raw.strip()
            if not line:
                continue
            try:
                if shell.execute(line):
                    break
            except DFSError as exc:
                print(exc)
            except Exception as exc:  # keep the shell alive on unexpected errors
                print(f"Error: {exc}")
            sys.stdout.flush()
    except KeyboardInterrupt:
        pass
    finally:
        shell.shutdown()
        sys.stdout.flush()


if __name__ == "__main__":
    main()
