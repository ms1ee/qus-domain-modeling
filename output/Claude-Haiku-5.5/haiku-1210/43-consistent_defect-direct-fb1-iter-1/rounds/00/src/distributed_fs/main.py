"""Command-line entry point. Run as: python src/distributed_fs/main.py"""

import os
import re
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in (default users: user1/password123, user2/password234, user3/password345)
  logout                             Log out and clear local cache
  create <filename> <permission>     Create a file; permission: writable | readonly | private (full also accepted)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file (use \\n for newlines)
  delete <filename>                  Delete a file
  search <keyword>                   Search accessible files and local cache
  ls [username]                      List files of a user and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica consistency
  status                             Show sessions, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize the system directories
  cleanup                            Delete user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""

USAGE = {
    "login": "Usage: login <username> <password>",
    "create": "Usage: create <filename> <permission>",
    "read": "Usage: read <filename>",
    "write": 'Usage: write <filename> "<content>"',
    "delete": "Usage: delete <filename>",
    "search": "Usage: search <keyword>",
}

WRITE_QUOTED = re.compile(r'^(\S+)\s+(["\'])(.*)\2$', re.DOTALL)
WRITE_PLAIN = re.compile(r'^(\S+)\s+(.*)$', re.DOTALL)


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)

    def prompt(self):
        return f"{self.client.username}> " if self.client.username else "> "

    def execute(self, line):
        """Run one command line. Returns False when the shell should exit."""
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        rest = parts[1].strip() if len(parts) > 1 else ""
        if cmd in ("exit", "quit"):
            return False
        handler = getattr(self, "cmd_" + cmd.replace("-", "_"), None)
        if handler is None:
            print(f"Unknown command: {cmd}. Type 'help' for a list of commands.")
            return True
        handler(rest)
        return True

    def shutdown(self):
        if self.client.session_id:
            self.client.logout()

    # ------------------------------------------------------------ commands
    def cmd_help(self, rest):
        print(HELP_TEXT)

    def cmd_login(self, rest):
        args = rest.split()
        if len(args) != 2:
            print(USAGE["login"])
            return
        print(self.client.login(args[0], args[1]))

    def cmd_logout(self, rest):
        print(self.client.logout())

    def cmd_create(self, rest):
        args = rest.split()
        if len(args) != 2:
            print(USAGE["create"])
            return
        print(self.client.create_file(args[0], args[1]))

    def cmd_read(self, rest):
        args = rest.split()
        if len(args) != 1:
            print(USAGE["read"])
            return
        name = args[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)

    def cmd_write(self, rest):
        match = WRITE_QUOTED.match(rest)
        if match:
            name, content = match.group(1), match.group(3)
        else:
            match = WRITE_PLAIN.match(rest)
            if not match:
                print(USAGE["write"])
                return
            name, content = match.group(1), match.group(2)
        content = content.replace("\\n", "\n")
        print(self.client.write_file(name, content))

    def cmd_delete(self, rest):
        args = rest.split()
        if len(args) != 1:
            print(USAGE["delete"])
            return
        print(self.client.delete_file(args[0]))

    def cmd_search(self, rest):
        if not rest:
            print(USAGE["search"])
            return
        for line in self.client.search(rest.split()[0]):
            print(line)

    def cmd_ls(self, rest):
        args = rest.split()
        owner = args[0] if args else None
        for line in self.client.list_files(owner):
            print(line)

    def cmd_clear_cache(self, rest):
        print(self.client.clear_cache())

    def cmd_integrity(self, rest):
        for line in self.client.integrity():
            print(line)

    def cmd_status(self, rest):
        for line in self.proxy.status_lines():
            print(line)

    def cmd_config(self, rest):
        for line in self.proxy.config_lines():
            print(line)

    def cmd_init(self, rest):
        print(self.proxy.init_system())

    def cmd_cleanup(self, rest):
        print(self.proxy.cleanup_system())
        self.client.clear_cache()


def main():
    shell = Shell()
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                sys.stdout.write(shell.prompt())
                sys.stdout.flush()
            raw = sys.stdin.readline()
            if raw == "":
                break  # end of input
            line = raw.strip()
            if not line:
                continue
            try:
                if not shell.execute(line):
                    break
            except FSError as exc:
                print(exc)
            except KeyboardInterrupt:
                break
            except Exception as exc:  # keep the shell alive on unexpected errors
                print(f"Error: {exc}")
    finally:
        shell.shutdown()
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
