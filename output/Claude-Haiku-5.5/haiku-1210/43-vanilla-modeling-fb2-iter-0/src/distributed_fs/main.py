"""Command line entry point for the simplified distributed file system.

Run from the task root with:  python src/distributed_fs/main.py
"""

import os
import re
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import DFSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

WRITE_PATTERN = re.compile(r'^write\s+(\S+)\s+"(.*)"\s*$', re.DOTALL | re.IGNORECASE)
_ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}

HELP_TEXT = """Commands:
  login <username> <password>          Log in
  logout                               Log out
  create <filename> <permission>       Create a file (full|writable|readonly|private)
  read <filename>                      Read a file
  write <filename> "<content>"         Write a file
  delete <filename>                    Delete a file
  search <keyword>                     Search files
  ls [username]                        List a user's files and their distribution
  clear-cache                          Clear the local cache
  integrity                            Check data integrity of all files
  status                               Show system status
  config                               Show system configuration
  init                                 Initialize the system directories
  cleanup                              Delete user data (keeps config)
  help                                 Show this help
  exit                                 Exit the system"""


def unescape_content(raw):
    return re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), "\\" + m.group(1)),
                  raw, flags=re.DOTALL)


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.commands = {
            "help": self.cmd_help,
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
        }

    def _require_login(self):
        if self.client.session_id is None:
            print("Not logged in. Please login first.")
            return False
        return True

    def handle(self, line):
        """Process one command line. Returns False when the shell should exit."""
        parts = line.split()
        command = parts[0].lower()
        args = parts[1:]
        if command == "exit":
            print("Goodbye.")
            return False
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            handler(line, args)
        except DFSError as exc:
            print(str(exc))
        except (OSError, ValueError) as exc:
            print(f"Error: {exc}")
        return True

    # ----- handlers --------------------------------------------------------

    def cmd_help(self, line, args):
        print(HELP_TEXT)

    def cmd_login(self, line, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Logout first.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, line, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def cmd_create(self, line, args):
        if not self._require_login():
            return
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, line, args):
        if not self._require_login():
            return
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        sys.stdout.write(content)
        if content and not content.endswith("\n"):
            sys.stdout.write("\n")
        sys.stdout.flush()

    def cmd_write(self, line, args):
        if not self._require_login():
            return
        match = WRITE_PATTERN.match(line.strip())
        if not match:
            print('Usage: write <filename> "<content>"')
            return
        self.client.write_file(match.group(1), unescape_content(match.group(2)))
        print("File written successfully.")

    def cmd_delete(self, line, args):
        if not self._require_login():
            return
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, line, args):
        if not self._require_login():
            return
        if not args:
            print("Usage: search <keyword>")
            return
        results = self.client.search(" ".join(args))
        if not results:
            print("No files found.")
            return
        for item in results:
            locations = ",".join(item["locations"]) or "-"
            cached = "yes" if item["cached"] else "no"
            print(f"{item['file_name']}  owner={item['owner']}  permission={item['permission']}"
                  f"  locations={locations}  cached={cached}")

    def cmd_ls(self, line, args):
        if not self._require_login():
            return
        owner = args[0] if args else None
        entries = self.client.list_files(owner)
        if not entries:
            print("No files found.")
            return
        for item in entries:
            replicas = " ".join(f"{sid}={state}" for sid, state in item["replicas"].items())
            print(f"{item['file_name']}  owner={item['owner']}  permission={item['permission']}"
                  f"  size={item['size']}  replicas: {replicas}")

    def cmd_clear_cache(self, line, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, line, args):
        results = self.proxy.integrity_check(self.client.session_id)
        if not results:
            print("No files to check.")
            return
        for item in results:
            replicas = " ".join(f"{sid}={state}" for sid, state in item["replicas"].items())
            text = (f"{item['file_name']} (owner={item['owner']}): {item['consistency']}"
                    f" | replicas: {replicas}")
            if item["repaired"]:
                text += f" | repaired: {','.join(item['repaired'])}"
            print(text)

    def cmd_status(self, line, args):
        status = self.proxy.status(self.client.session_id)
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage Servers:")
        for sid, state in status["servers"].items():
            print(f"  {sid}: {state}")
        print("File Distribution:")
        for sid, count in status["distribution"].items():
            print(f"  {sid}: {count} file(s)")
        for file_id, locations in status["files"].items():
            print(f"  {file_id}: {', '.join(locations) or 'none'}")

    def cmd_config(self, line, args):
        config = self.proxy.show_config()
        print(f"Storage server count: {config['storage_server_count']}")
        print(f"Maximum clients: {config['max_clients']}")
        print(f"Cache capacity limit: {config['cache_size']} files")
        print(f"Operation timeout: {config['operation_timeout']} seconds")

    def cmd_init(self, line, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, line, args):
        self.proxy.cleanup_system()
        print("System cleanup completed.")

    def shutdown(self):
        try:
            self.client.logout()
        except (DFSError, OSError):
            self.client.release_resources()


def main():
    shell = Shell()
    try:
        while True:
            try:
                raw = input()
            except EOFError:
                break
            line = raw.strip()
            if not line:
                continue
            if not shell.handle(line):
                break
    except KeyboardInterrupt:
        print()
    finally:
        shell.shutdown()


if __name__ == "__main__":
    main()
