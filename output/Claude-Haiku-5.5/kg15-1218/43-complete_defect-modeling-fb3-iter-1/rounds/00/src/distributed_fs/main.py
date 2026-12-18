"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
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
  login <username> <password>
  logout
  create <filename> <permission>      permission: full, writable, readonly, private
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


def print_listing(rows):
    if not rows:
        print("No files found.")
        return
    print(f"{'NAME':<24}{'OWNER':<12}{'PERMISSION':<12}{'SIZE':>8}  DISTRIBUTION")
    for row in rows:
        distribution = ", ".join(f"{name}={state}" for name, state in row["distribution"].items())
        print(f"{row['name']:<24}{row['owner']:<12}{row['permission']:<12}{row['size']:>8}  {distribution}")


def print_search(cache_matches, server_matches):
    print("Local cache matches:")
    if not cache_matches:
        print("  none")
    for name in cache_matches:
        print(f"  {name}")
    print("Storage server matches:")
    if not server_matches:
        print("  none")
    for row in server_matches:
        locations = ", ".join(row["locations"]) or "no replicas"
        print(f"  {row['name']} (owner={row['owner']}, permission={row['permission']}) at {locations}")


def print_integrity(report):
    if not report:
        print("No files to check.")
        return
    for row in report:
        replicas = ", ".join(f"{name}={state}" for name, state in row["replicas"].items())
        print(f"{row['key']}: {row['consistency']} [{replicas}] {row['action']}")
    print(f"Checked {len(report)} file(s).")


def print_status(status):
    print("Active clients:")
    if not status["clients"]:
        print("  none")
    for client in status["clients"]:
        print(f"  {client['client_id']} user={client['username']} "
              f"login_time={client['login_time']} status=online")
    print("Storage servers:")
    for server in status["servers"]:
        print(f"  {server['name']}: {server['health']}, files={server['file_count']}, path={server['path']}")
    print("File distribution:")
    if not status["files"]:
        print("  none")
    for item in status["files"]:
        locations = ", ".join(item["locations"]) or "no replicas"
        print(f"  {item['key']} -> {locations}")


def print_config(config):
    print("System configuration:")
    print(f"  Storage servers: {config['storage_servers']}")
    print(f"  Maximum clients: {config['max_clients']}")
    print(f"  Cache capacity limit: {config['cache_size']}")
    print(f"  Operation timeout (seconds): {config['operation_timeout']}")


def _dispatch(command, args, proxy, client):
    """Execute one parsed command. Returns False when the program should exit."""
    if command == "exit":
        return False
    if command == "help":
        print(HELP_TEXT)
    elif command == "login":
        if len(args) != 2:
            print("Usage: login <username> <password>")
        else:
            print(client.login(args[0], args[1]))
    elif command == "logout":
        print(client.logout())
    elif command == "create":
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
        else:
            print(client.create_file(args[0], args[1]))
    elif command == "read":
        if len(args) != 1:
            print("Usage: read <filename>")
        else:
            print(client.read_file(args[0]))
    elif command == "write":
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
        else:
            print(client.write_file(args[0], " ".join(args[1:])))
    elif command == "delete":
        if len(args) != 1:
            print("Usage: delete <filename>")
        else:
            print(client.delete_file(args[0]))
    elif command == "search":
        if len(args) != 1:
            print("Usage: search <keyword>")
        else:
            cache_matches, server_matches = client.search(args[0])
            print_search(cache_matches, server_matches)
    elif command == "ls":
        if len(args) > 1:
            print("Usage: ls [username]")
        else:
            print_listing(client.list_files(args[0] if args else None))
    elif command == "clear-cache":
        print(client.clear_cache())
    elif command == "integrity":
        print_integrity(proxy.integrity())
    elif command == "status":
        print_status(proxy.status())
    elif command == "config":
        print_config(proxy.get_config())
    elif command == "init":
        print(proxy.init_system())
    elif command == "cleanup":
        print(proxy.cleanup_system())
    else:
        print(f"Unknown command: {command}. Type 'help' for the command list.")
    return True


def run_command(line, proxy, client):
    """Parse and run one command line. Returns False when the program should exit."""
    try:
        tokens = shlex.split(line)
    except ValueError as exc:
        print(f"Error: malformed command ({exc}).")
        return True
    if not tokens:
        return True
    command = tokens[0].lower()
    args = tokens[1:]
    try:
        return _dispatch(command, args, proxy, client)
    except FSError as exc:
        print(exc.message)
        return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    print("Simplified distributed file system ready. Type 'help' for commands.")
    try:
        while True:
            line = sys.stdin.readline()
            if line == "":
                break
            if not run_command(line.strip(), proxy, client):
                break
    except KeyboardInterrupt:
        print()
    finally:
        client.shutdown()


if __name__ == "__main__":
    main()
