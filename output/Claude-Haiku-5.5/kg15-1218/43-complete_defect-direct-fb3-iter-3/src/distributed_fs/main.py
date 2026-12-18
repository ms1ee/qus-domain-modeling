"""Command-line entry point: python src/distributed_fs/main.py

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
  login <username> <password>        log in as a user
  logout                             log out the current user
  create <filename> <permission>     create a file (full, writable, readonly, private)
  read <filename>                    read a file
  write <filename> "<content>"       write a file
  delete <filename>                  delete a file
  search <keyword>                   search local cache and storage servers
  ls                                 list your files and their distribution
  clear-cache                        clear the local cache
  integrity                          check data integrity of all replicas
  status                             show clients, storage servers and file distribution
  config                             show system configuration
  init                               initialize the system directories
  cleanup                            delete user data (config is preserved)
  help                               show this help
  exit                               exit the system"""


def _print_lines(lines):
    for line in lines:
        print(line)


def _expect(args, count, usage):
    if len(args) != count:
        raise FSError(f"Usage: {usage}")


def _expect_range(args, low, high, usage):
    if not (low <= len(args) <= high):
        raise FSError(f"Usage: {usage}")


def execute(client, proxy, tokens):
    """Execute one parsed command. Returns False when the program should exit."""
    cmd = tokens[0].lower()
    args = tokens[1:]

    if cmd == "login":
        _expect(args, 2, "login <username> <password>")
        print(client.login(args[0], args[1]))
    elif cmd == "logout":
        print(client.logout())
    elif cmd == "create":
        _expect_range(args, 1, 2, "create <filename> <permission>")
        permission = args[1] if len(args) == 2 else "private"
        print(client.create_file(args[0], permission))
    elif cmd == "read":
        _expect(args, 1, "read <filename>")
        print(client.read_file(args[0]))
    elif cmd == "write":
        if len(args) < 2:
            raise FSError('Usage: write <filename> "<content>"')
        print(client.write_file(args[0], " ".join(args[1:])))
    elif cmd == "delete":
        _expect(args, 1, "delete <filename>")
        print(client.delete_file(args[0]))
    elif cmd == "search":
        if not args:
            raise FSError("Usage: search <keyword>")
        results = client.search(" ".join(args))
        if results:
            _print_lines(results)
        else:
            print("No matching files found.")
    elif cmd == "ls":
        _expect(args, 0, "ls")
        results = client.list_files()
        if results:
            _print_lines(results)
        else:
            print("No files found.")
    elif cmd == "clear-cache":
        _expect(args, 0, "clear-cache")
        print(client.clear_cache())
    elif cmd == "integrity":
        _print_lines(proxy.integrity_check(client.session_id))
    elif cmd == "status":
        _print_lines(proxy.status())
    elif cmd == "config":
        _print_lines(proxy.config_info())
    elif cmd == "init":
        print(proxy.init_system())
    elif cmd == "cleanup":
        print(proxy.cleanup_system())
    elif cmd == "help":
        print(HELP_TEXT)
    elif cmd == "exit":
        return False
    else:
        print(f"Unknown command: {cmd}. Type 'help' for a list of commands.")
    return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    print("Distributed file system ready. Type 'help' for commands.")
    while True:
        line = sys.stdin.readline()
        if line == "":
            break
        line = line.strip()
        if not line:
            continue
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            continue
        if not tokens:
            continue
        try:
            if not execute(client, proxy, tokens):
                break
        except FSError as exc:
            print(exc)
        except OSError as exc:
            print(f"System error: {exc}")
    if client.logged_in:
        try:
            client.logout()
        except (FSError, OSError):
            pass
    print("Goodbye.")


if __name__ == "__main__":
    main()
