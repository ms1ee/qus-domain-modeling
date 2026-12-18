"""Command-line entry point: reads commands from stdin and drives one client process."""

import os
import shlex
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)
if sys.path and os.path.abspath(sys.path[0] or os.curdir) == _THIS_DIR:
    sys.path.pop(0)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.config import ensure_layout  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: full, writable, readonly, private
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

LOGIN_REQUIRED = {"logout", "create", "read", "write", "delete", "search", "ls"}


def print_status(status):
    clients = status["clients"]
    print(f"Active clients: {len(clients)}/{status['max_clients']}")
    for info in clients:
        print(f"  client{info['client_id']}: user={info['username']} pid={info['pid']} "
              f"status={info['status']} login_time={info['login_time']}")
    print("Storage servers:")
    for name, info in status["servers"].items():
        print(f"  {name}: {info['status']} (replicas stored: {info['files']})")
    print("File distribution:")
    if not status["files"]:
        print("  (no files)")
    for file_id, info in status["files"].items():
        dist = ", ".join(f"{s}={st}" for s, st in info["replicas"].items())
        print(f"  {file_id} (owner={info['owner']}): {dist}")


def print_config(cfg):
    print(f"Storage servers: {len(cfg['storage_servers'])} ({', '.join(cfg['storage_servers'])})")
    print(f"Maximum clients: {cfg['max_clients']}")
    print(f"Cache capacity limit: {cfg['cache_size']} files")
    print(f"Operation timeout: {cfg['operation_timeout']} seconds")
    print(f"Maximum file size: {cfg['max_file_size']} bytes")


def print_integrity(results):
    if not results:
        print("No files to check.")
        return
    counts = {"CONSISTENT": 0, "REPAIRED": 0, "LOST": 0, "INCONSISTENT": 0}
    for item in results:
        states = ", ".join(f"{s}={st}" for s, st in item["states"].items())
        line = f"{item['file_id']}: {item['status']} [{states}]"
        if item["repaired"]:
            line += f" repaired={','.join(item['repaired'])}"
        if item["degraded"]:
            line += " (degraded)"
        print(line)
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    print(f"Checked {len(results)} file(s): {counts['CONSISTENT']} consistent, "
          f"{counts['REPAIRED']} repaired, {counts['INCONSISTENT']} inconsistent, "
          f"{counts['LOST']} lost.")


class Shell:
    """Dispatches parsed command lines to proxy and client operations."""

    def __init__(self):
        ensure_layout()
        self.proxy = Proxy()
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
        }

    def shutdown(self):
        if self.client.is_logged_in():
            try:
                self.client.logout()
            except FSError:
                pass

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Error: unmatched quote in command.")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        if command == "exit":
            self.shutdown()
            print("Goodbye.")
            return False
        if command in LOGIN_REQUIRED and not self.client.is_logged_in():
            print("Not logged in. Please login first.")
            return True
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except (OSError, ValueError) as exc:
            print(f"Error: {exc}")
        return True

    # ----------------------------------------------------------- handlers
    def _cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.is_logged_in():
            print(f"Already logged in as {self.client.username}. Logout first.")
            return
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}.")

    def _cmd_logout(self, args):
        self.client.logout()
        print("Logged out.")

    def _cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        sys.stdout.write(content)
        if not content.endswith("\n"):
            print()

    def _cmd_write(self, args):
        if not args:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        results = self.client.search(args[0])
        if not results:
            print("No matching files found.")
            return
        for item in results:
            locations = ", ".join(item["locations"]) or "-"
            print(f"{item['name']} owner={item['owner']} permission={item['permission']} "
                  f"locations={locations}")

    def _cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        owner = args[0] if args else None
        entries = self.client.list_files(owner)
        target = owner or self.client.username
        print(f"Files of {target}:")
        if not entries:
            print("  (no files)")
            return
        for item in entries:
            dist = " ".join(f"{s}={st}" for s, st in item["distribution"].items())
            print(f"  {item['name']}  permission={item['permission']}  "
                  f"size={item['size']}B  {dist}")

    def _cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _cmd_integrity(self, args):
        print_integrity(self.proxy.integrity_check())

    def _cmd_status(self, args):
        print_status(self.proxy.status())

    def _cmd_config(self, args):
        print_config(self.proxy.config_info())

    def _cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup()
        print("System cleaned up. All user data has been deleted.")

    def _cmd_help(self, args):
        print(HELP_TEXT)


def main():
    shell = Shell()
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                print("fs> ", end="", flush=True)
            line = sys.stdin.readline()
            if not line:
                shell.shutdown()
                break
            line = line.strip()
            if not line:
                continue
            if not shell.execute(line):
                break
    except KeyboardInterrupt:
        print()
        shell.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
