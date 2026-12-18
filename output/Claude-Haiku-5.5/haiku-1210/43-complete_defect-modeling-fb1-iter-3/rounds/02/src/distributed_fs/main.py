"""Command-line entry point of the simplified distributed file system.

Run as a script from the task root:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""
import os
import shlex
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)
# When run as a script, sys.path[0] is the package directory. Replace it with
# src/ so that the absolute imports "distributed_fs.<module>" resolve, and so
# that package module names never shadow standard library modules.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _PACKAGE_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.common import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402
from distributed_fs.system import cleanup_system, init_system  # noqa: E402


HELP_TEXT = """Commands:
  login <username> <password>        Log in to the system
  logout                             Log out of the current session
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file (cache first)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search files in cache and storage servers
  ls [username]                      List files of a user and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check integrity and replica consistency
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


def format_distribution(distribution):
    if not distribution:
        return "no replicas"
    return ", ".join(f"{server}={state}" for server, state in sorted(distribution.items()))


def print_files(records):
    if not records:
        print("No files found.")
        return
    for record in records:
        print(
            f"{record['name']} | owner={record['owner']} | permission={record['permission']} | "
            f"size={record['size']} | {format_distribution(record['distribution'])}"
        )


def print_search(results):
    if not results:
        print("No files found.")
        return
    for record in results:
        locations = ",".join(record["locations"]) or "none"
        print(
            f"{record['name']} | owner={record['owner']} | permission={record['permission']} | "
            f"locations={locations}"
        )


def print_integrity(results):
    if not results:
        print("No files to check.")
        return
    for record in results:
        print(
            f"{record['name']} (owner={record['owner']}): status={record['status']} | "
            f"replicas: {format_distribution(record['distribution'])}"
        )


def print_status(status):
    clients = status["clients"]
    print(f"Active clients: {len(clients)}/{status['max_clients']}")
    for client in clients:
        print(f"  {client.get('client_id')} user={client.get('username')} "
              f"logged_in_at={client.get('login_time')}")
    print("Storage servers:")
    for name, state in sorted(status["servers"].items()):
        print(f"  {name}: {state}")
    print("File distribution:")
    if not status["files"]:
        print("  No files.")
    for record in status["files"]:
        print(f"  {record['owner']}/{record['name']}: {format_distribution(record['distribution'])}")


def print_config(config):
    print(f"Storage server count: {config['storage_server_count']}")
    print(f"Maximum clients: {config['max_clients']}")
    print(f"Cache capacity limit: {config['cache_size']} files")
    print(f"Operation timeout: {config['operation_timeout']} seconds")


def execute(line, proxy, client):
    """Execute one command line. Returns False when the shell should stop."""
    try:
        tokens = shlex.split(line)
    except ValueError:
        raise FSError("Invalid command: unbalanced quotes.")
    if not tokens:
        return True
    command = tokens[0].lower()
    args = tokens[1:]

    if command == "exit":
        if client.session_id is not None:
            try:
                client.logout()
            except FSError:
                pass
        print("Goodbye.")
        return False
    if command == "login":
        if len(args) != 2:
            raise FSError("Usage: login <username> <password>")
        print(client.login(args[0], args[1]))
    elif command == "logout":
        print(client.logout())
    elif command == "create":
        if len(args) != 2:
            raise FSError("Usage: create <filename> <permission>")
        print(client.create_file(args[0], args[1]))
    elif command == "read":
        if len(args) != 1:
            raise FSError("Usage: read <filename>")
        print(client.read_file(args[0]))
    elif command == "write":
        if len(args) < 2:
            raise FSError('Usage: write <filename> "<content>"')
        print(client.write_file(args[0], " ".join(args[1:])))
    elif command == "delete":
        if len(args) != 1:
            raise FSError("Usage: delete <filename>")
        print(client.delete_file(args[0]))
    elif command == "search":
        if len(args) != 1:
            raise FSError("Usage: search <keyword>")
        print_search(client.search_files(args[0]))
    elif command == "ls":
        if len(args) > 1:
            raise FSError("Usage: ls [username]")
        print_files(client.list_files(args[0] if args else None))
    elif command == "clear-cache":
        print(client.clear_cache())
    elif command == "integrity":
        print_integrity(client.integrity_check())
    elif command == "status":
        print_status(client.status())
    elif command == "config":
        print_config(client.config())
    elif command == "init":
        print(init_system())
    elif command == "cleanup":
        print(cleanup_system())
    elif command == "help":
        print(HELP_TEXT)
    else:
        raise FSError(f"Unknown command: {command}. Type 'help' for usage.")
    return True


def run(stream, proxy, client):
    for raw_line in stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            keep_running = execute(line, proxy, client)
        except FSError as exc:
            print(exc.message)
            continue
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
            continue
        sys.stdout.flush()
        if not keep_running:
            break


def main():
    proxy = Proxy()
    client = Client(proxy)
    try:
        run(sys.stdin, proxy, client)
    finally:
        if client.session_id is not None:
            try:
                client.logout()
            except FSError:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
