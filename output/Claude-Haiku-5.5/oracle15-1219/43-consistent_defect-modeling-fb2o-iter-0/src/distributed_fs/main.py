"""Command-line entry point for the simplified distributed file system.

Run as a script from the task root:  python src/distributed_fs/main.py
"""
import os
import shlex
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)

# When executed as a script, sys.path[0] is the package directory. Remove it so
# that modules such as "client" or "proxy" cannot shadow other imports, and put
# src/ on the path so that "distributed_fs.<module>" imports resolve.
sys.path = [p for p in sys.path if os.path.abspath(p or os.curdir) != _PACKAGE_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FileSystemError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402


HELP_TEXT = """Commands:
  login <username> <password>        Log in (default users: user1/password123, user2/password234, user3/password345)
  logout                             Log out and release local resources
  create <filename> <permission>     Create a file (permission: writable, readonly, private, shared)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search files by keyword
  ls [username]                      List files of a user and their replica distribution
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all files and repair replicas
  status                             Show active sessions, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize the system directory structure
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Exit the program"""


def _expect(args, minimum, usage):
    if len(args) < minimum:
        raise FileSystemError(f"Usage: {usage}")


def run_command(client, args):
    """Execute one parsed command and return the text to display."""
    command = args[0].lower()

    if command == "help":
        return HELP_TEXT
    if command == "login":
        _expect(args, 3, "login <username> <password>")
        return client.login(args[1], args[2])
    if command == "logout":
        return client.logout()
    if command == "create":
        _expect(args, 2, "create <filename> <permission>")
        permission = args[2] if len(args) > 2 else "private"
        return client.create_file(args[1], permission)
    if command == "read":
        _expect(args, 2, "read <filename>")
        content = client.read_file(args[1])
        return f"--- Content of {args[1]} ---\n{content}"
    if command == "write":
        _expect(args, 2, 'write <filename> "<content>"')
        return client.write_file(args[1], " ".join(args[2:]))
    if command == "delete":
        _expect(args, 2, "delete <filename>")
        return client.delete_file(args[1])
    if command == "search":
        _expect(args, 2, "search <keyword>")
        return client.search(args[1])
    if command == "ls":
        return client.list_files(args[1] if len(args) > 1 else None)
    if command in ("clear-cache", "clear_cache"):
        return client.clear_cache()
    if command == "integrity":
        return client.integrity()
    if command == "status":
        return client.status()
    if command == "config":
        return client.config()
    if command == "init":
        return client.init_system()
    if command == "cleanup":
        return client.cleanup()
    return "Unknown command. Type 'help' for usage."


def main():
    proxy = Proxy()
    client = Client(proxy)
    interactive = sys.stdin.isatty()

    while True:
        if interactive:
            sys.stdout.write("dfs> ")
            sys.stdout.flush()
        line = sys.stdin.readline()
        if line == "":
            break
        line = line.strip()
        if not line:
            continue
        try:
            args = shlex.split(line)
        except ValueError:
            print("Error: unmatched quotation mark in command.")
            continue
        if not args:
            continue
        if args[0].lower() == "exit":
            break

        try:
            output = run_command(client, args)
        except FileSystemError as exc:
            output = str(exc)
        except Exception as exc:  # keep the shell alive on unexpected errors
            output = f"Error: {exc}"

        if output:
            print(output)
        sys.stdout.flush()

    if client.session_id:
        try:
            client.logout()
        except Exception:
            pass


if __name__ == "__main__":
    main()
