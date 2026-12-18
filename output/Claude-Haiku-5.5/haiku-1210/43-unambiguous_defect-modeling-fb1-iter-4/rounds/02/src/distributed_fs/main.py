"""Command-line entry point.

Run as:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import DFSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Show file content
  write <filename> "<content>"       Write file content
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica integrity
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete all user data (config is kept)
  help                               Show this help
  exit                               Exit the system"""


def _print_search(local, remote):
    if not local and not remote:
        print("No files found.")
        return
    for name in local:
        print(f"[cache] {name}")
    for item in remote:
        locations = ",".join(item["locations"]) or "none"
        print(f"[storage] {item['identifier']} owner={item['owner']} "
              f"permission={item['permission']} locations={locations}")


def _print_listing(files):
    if not files:
        print("No files found.")
        return
    for item in files:
        replicas = " ".join(f"{sid}={state}" for sid, state in item["replicas"].items())
        print(f"{item['identifier']} | permission={item['permission']} | "
              f"size={item['size']} bytes | {replicas}")


def _print_integrity(report):
    if not report:
        print("No files to check.")
        return
    for item in report:
        statuses = " ".join(f"{sid}={state}" for sid, state in item["statuses"].items())
        print(f"{item['identifier']}: {statuses} -> {item['consistency']}")
    print(f"Checked {len(report)} file(s).")


def _print_status(status):
    print("Active clients:")
    clients = status["active_clients"]
    if not clients:
        print("  none")
    for session in clients:
        print(f"  client={session['client_id']} user={session['username']} "
              f"status={session['login_status']} since={session['login_time']}")
    print("Storage servers:")
    for sid, info in status["storage_servers"].items():
        state = "healthy" if info["healthy"] else "unavailable"
        print(f"  {sid}: {state} ({info['path']})")
    print("File distribution:")
    for sid, count in status["file_distribution"].items():
        print(f"  {sid}: {count} file(s)")
    print(f"Total files: {status['file_count']}")


def _print_config(config):
    servers = config["storage_servers"]
    print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
    print(f"Maximum clients: {config['max_clients']}")
    print(f"Cache capacity limit: {config['cache_size']} files")
    print(f"Operation timeout: {config['operation_timeout']} seconds")
    print(f"Maximum file size: {config['max_file_size'] // 1024}KB")


def _usage(text):
    print(f"Usage: {text}")


def _dispatch(command, args, proxy, client):
    """Execute one command. Returns False when the shell should stop."""
    if command in ("exit", "quit"):
        print("Goodbye.")
        return False
    if command == "help":
        print(HELP_TEXT)
    elif command == "login":
        if len(args) != 2:
            _usage("login <username> <password>")
        else:
            client.login(args[0], args[1])
            print(f"Login successful. Welcome, {args[0]}.")
    elif command == "logout":
        client.logout()
        print("Logged out.")
    elif command == "create":
        if len(args) not in (1, 2):
            _usage("create <filename> <permission>")
        else:
            permission = args[1] if len(args) == 2 else "private"
            client.create_file(args[0], permission)
            print("File created successfully.")
    elif command == "read":
        if len(args) != 1:
            _usage("read <filename>")
        else:
            print(client.read_file(args[0]))
    elif command == "write":
        if len(args) < 2:
            _usage('write <filename> "<content>"')
        else:
            client.write_file(args[0], " ".join(args[1:]))
            print("File written successfully.")
    elif command == "delete":
        if len(args) != 1:
            _usage("delete <filename>")
        else:
            client.delete_file(args[0])
            print("File deleted successfully.")
    elif command == "search":
        if not args:
            _usage("search <keyword>")
        else:
            local, remote = client.search(" ".join(args))
            _print_search(local, remote)
    elif command == "ls":
        owner = args[0] if args else None
        _print_listing(client.list_files(owner))
    elif command == "clear-cache":
        client.clear_cache()
        print("Cache cleared.")
    elif command == "integrity":
        _print_integrity(client.check_integrity())
    elif command == "status":
        _print_status(client.system_status())
    elif command == "config":
        _print_config(proxy.system_config)
    elif command == "init":
        proxy.initialize_system()
        print("System initialized.")
    elif command == "cleanup":
        proxy.cleanup_system()
        client.reset_local_state()
        print("System cleaned up.")
    else:
        print(f"Unknown command: {command}. Type 'help' for usage.")
    return True


def execute(line, proxy, client):
    """Parse and run one input line. Returns False when the shell should exit."""
    try:
        tokens = shlex.split(line)
    except ValueError as exc:
        print(f"Invalid command syntax: {exc}")
        return True
    if not tokens:
        return True
    command, args = tokens[0].lower(), tokens[1:]
    try:
        return _dispatch(command, args, proxy, client)
    except DFSError as exc:
        print(exc)
    except Exception as exc:
        print(f"Error: {exc}")
    return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    interactive = sys.stdin.isatty()
    try:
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
            if not execute(line, proxy, client):
                break
    except KeyboardInterrupt:
        print()
    finally:
        client.close()


if __name__ == "__main__":
    main()
