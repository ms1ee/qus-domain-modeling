"""Command-line entry point. Run as: python src/distributed_fs/main.py"""
import os
import sys

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.config import FSError, ensure_directories  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out the current user
  create <filename> <permission>     Create a file (writable, readonly, private, full)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List files of a user and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity of all files
  status                             Show sessions, storage servers and distribution
  config                             Show system configuration
  init                               Initialize the directory structure
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Log out (if needed) and exit"""


class Shell:
    def __init__(self):
        ensure_directories()
        self.proxy = Proxy()
        self.client = Client(self.proxy)

    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        while True:
            if interactive:
                print("> ", end="", flush=True)
            line = stream.readline()
            if line == "":
                break
            try:
                if not self.execute(line):
                    break
            except FSError as exc:
                print(exc.message)
            except OSError as exc:
                print(f"System error: {exc}")
        self._shutdown()

    def _shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        line = line.strip()
        if not line:
            return True
        pieces = line.split(None, 1)
        cmd = pieces[0].lower()
        rest = pieces[1].strip() if len(pieces) > 1 else ""
        args = rest.split()

        if cmd == "help":
            print(HELP_TEXT)
        elif cmd == "login":
            if len(args) != 2:
                print("Usage: login <username> <password>")
            else:
                self.client.login(args[0], args[1])
                print("Login successful.")
        elif cmd == "logout":
            self.client.logout()
            print("Logged out successfully.")
        elif cmd == "exit":
            self._shutdown()
            print("Goodbye.")
            return False
        elif cmd == "create":
            if len(args) != 2:
                print("Usage: create <filename> <permission>")
            else:
                self.client.create_file(args[0], args[1])
                print("File created successfully.")
        elif cmd == "read":
            if len(args) != 1:
                print("Usage: read <filename>")
            else:
                content = self.client.read_file(args[0])
                print(f"--- Content of {args[0]} ---")
                print(content)
        elif cmd == "write":
            self._handle_write(rest)
        elif cmd == "delete":
            if len(args) != 1:
                print("Usage: delete <filename>")
            else:
                self.client.delete_file(args[0])
                print("File deleted successfully.")
        elif cmd == "search":
            if len(args) != 1:
                print("Usage: search <keyword>")
            else:
                results = self.client.search(args[0])
                if not results:
                    print("No matching files found.")
                for item in results:
                    print(item)
        elif cmd == "ls":
            if len(args) > 1:
                print("Usage: ls [username]")
            else:
                lines = self.client.list_files(args[0] if args else None)
                if not lines:
                    print("No files found.")
                for item in lines:
                    print(item)
        elif cmd == "clear-cache":
            print(self.client.clear_cache())
        elif cmd == "integrity":
            self._require_session()
            for item in self.proxy.integrity_check(self.client.session_id):
                print(item)
        elif cmd == "status":
            for item in self.proxy.status():
                print(item)
        elif cmd == "config":
            for item in self.proxy.config_lines():
                print(item)
        elif cmd == "init":
            print(self.proxy.init_system())
        elif cmd == "cleanup":
            print(self.proxy.cleanup_system())
        else:
            print("Unknown command. Type 'help' for available commands.")
        return True

    def _require_session(self):
        if not self.client.session_id:
            raise FSError("Not logged in. Please login first.")

    def _handle_write(self, rest):
        pieces = rest.split(None, 1)
        if not pieces:
            print('Usage: write <filename> "<content>"')
            return
        file_name = pieces[0]
        if len(pieces) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = pieces[1].strip()
        if len(content) >= 2 and content[0] == '"' and content[-1] == '"':
            content = content[1:-1]
        content = content.replace('\\"', '"')
        self.client.write_file(file_name, content)
        print("File written successfully.")


def main():
    Shell().run(sys.stdin)


if __name__ == "__main__":
    main()
