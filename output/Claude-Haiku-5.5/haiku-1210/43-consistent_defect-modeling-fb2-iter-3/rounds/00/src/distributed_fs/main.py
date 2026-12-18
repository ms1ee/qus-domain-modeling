"""Interactive command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
"""
import os
import shlex
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.protocol import STATUS_OK  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out
  create <filename> <permission>     Create a file (writable, readonly, private, shared)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search files in cache and storage servers
  ls [username]                      List files of a user with distribution status
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all files
  status                             Show system status
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete all user data (configuration is kept)
  help                               Show this help
  exit                               Log out and exit"""


def _show(response):
    if response.message:
        print(response.message)


def _usage(text):
    print(f"Usage: {text}")


def dispatch(tokens, proxy, client):
    """Execute one parsed command. Returns False when the program should exit."""
    command = tokens[0].lower()
    args = tokens[1:]

    if command == "exit":
        return False
    if command == "help":
        print(HELP_TEXT)
    elif command == "login":
        if len(args) != 2:
            _usage("login <username> <password>")
        else:
            _show(client.login(args[0], args[1]))
    elif command == "logout":
        _show(client.logout())
    elif command == "create":
        if len(args) not in (1, 2):
            _usage("create <filename> <permission>")
        else:
            permission = args[1] if len(args) == 2 else "writable"
            _show(client.create_file(args[0], permission))
    elif command == "read":
        if len(args) != 1:
            _usage("read <filename>")
        else:
            name = args[0]
            check = client.check_access(name, "read")
            if check.status_code != STATUS_OK:
                print(check.message)
            else:
                content = client.read_file(name)
                print(f"--- Content of {name} ---")
                print(content)
    elif command == "write":
        if len(args) < 2:
            _usage('write <filename> "<content>"')
        else:
            _show(client.write_file(args[0], " ".join(args[1:])))
    elif command == "delete":
        if len(args) != 1:
            _usage("delete <filename>")
        else:
            _show(client.delete_file(args[0]))
    elif command == "search":
        if len(args) < 1:
            _usage("search <keyword>")
        else:
            _show(client.search(" ".join(args)))
    elif command == "ls":
        if len(args) > 1:
            _usage("ls [username]")
        else:
            _show(client.list_files(args[0] if args else None))
    elif command == "clear-cache":
        _show(client.clear_cache())
    elif command == "integrity":
        _show(proxy.integrity_check())
    elif command == "status":
        _show(proxy.system_status())
    elif command == "config":
        _show(proxy.get_config())
    elif command == "init":
        _show(proxy.initialize())
    elif command == "cleanup":
        _show(proxy.cleanup())
    else:
        print(f"Unknown command: {command}. Type 'help' for usage.")
    return True


def run():
    proxy = Proxy()
    client = Client(proxy)
    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                tokens = shlex.split(line)
            except ValueError:
                print("Invalid command syntax.")
                continue
            if not tokens:
                continue
            try:
                if not dispatch(tokens, proxy, client):
                    break
            except FSError as error:
                print(error.message)
    finally:
        client.disconnect()


if __name__ == "__main__":
    run()
