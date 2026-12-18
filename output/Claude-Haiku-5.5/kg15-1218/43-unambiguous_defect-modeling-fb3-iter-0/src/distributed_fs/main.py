"""Command-line entry point. Run as: python src/distributed_fs/main.py"""
import os
import re
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import DFSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        log in as a user
  logout                             log out
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>                    read a file (cache first)
  write <filename> "<content>"       write text content (use \\n for new lines)
  delete <filename>                  delete a file
  search <keyword>                   search local cache and storage servers
  ls [username]                      list files and their distribution
  clear-cache                        clear the local cache
  integrity                          check data integrity of all files
  status                             show clients, storage servers and file distribution
  config                             show system configuration
  init                               initialize the system directories
  cleanup                            delete user data (config is kept)
  help                               show this help
  exit                               exit the system"""

WRITE_PATTERN = re.compile(r'^write\s+(\S+)\s+"(.*)"$', re.DOTALL)


def _print_search(result):
    local = result.get("cache", [])
    print("Local cache matches: " + (", ".join(local) if local else "(none)"))
    servers = result.get("servers", [])
    print("Storage server matches:" if servers else "Storage server matches: (none)")
    for item in servers:
        print(f"  {item['file_id']} (owner: {item['owner']}, permission: {item['permission']}) "
              f"on {', '.join(item['servers'])}")


def _print_listing(files, owner):
    if not files:
        print(f"No files found for {owner}.")
        return
    print(f"Files of {owner}:")
    for item in files:
        replicas = " ".join(f"{s}={state}" for s, state in sorted(item["replicas"].items()))
        print(f"  {item['name']} | permission={item['permission']} | "
              f"size={item['size_bytes']} bytes | {replicas}")


def _print_integrity(report):
    if not report:
        print("No files to check.")
        return
    for item in report:
        replicas = " ".join(f"{s}={state}" for s, state in sorted(item["replicas"].items()))
        line = f"{item['file_id']}: {item['status']} | replicas: {replicas}"
        if item["action"] != "none":
            line += f" | {item['action']}"
        print(line)


def _print_status(status):
    active = status["active_clients"]
    print(f"Active clients ({len(active)}/{status['max_clients']}):")
    if not active:
        print("  (none)")
    for item in active:
        print(f"  {item['client_id']} | user={item['username']} | pid={item['pid']} | "
              f"status={item['login_status']} | login={item['login_time']}")
    print("Storage servers:")
    for name, info in status["storage_servers"].items():
        print(f"  {name}: {info['status']} ({info['path']})")
    print("File distribution:")
    for name, files in status["file_distribution"].items():
        suffix = f": {', '.join(files)}" if files else ""
        print(f"  {name}: {len(files)} file(s){suffix}")
    cache = status.get("local_cache")
    if cache:
        print("Local cache:")
        print(f"  directory: {cache['directory']}")
        print(f"  capacity: {cache['capacity']} file(s), cached: {len(cache['files'])}")
        print(f"  hits: {cache['hits']}, misses: {cache['misses']}")


def _print_config(config):
    print(f"Storage server count: {len(config['storage_servers'])}")
    print(f"Maximum client count: {config['max_clients']}")
    print(f"Cache capacity limit: {config['cache_size']} file(s)")
    print(f"Operation timeout threshold: {config['operation_timeout']} seconds")
    print(f"Maximum file size: {config['max_file_size']} bytes")


def handle_line(line, proxy, client):
    """Execute one command line. Returns False when the session should end."""
    parts = line.split(None, 1)
    command = parts[0].lower()
    args = parts[1].split() if len(parts) > 1 else []

    if command == "login":
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return True
        client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}.")
    elif command == "logout":
        client.logout()
        print("Logged out successfully.")
    elif command == "create":
        if len(args) not in (1, 2):
            print("Usage: create <filename> <permission>")
            return True
        permission = args[1] if len(args) == 2 else "private"
        client.create_file(args[0], permission)
        print("File created successfully.")
    elif command == "read":
        if len(args) != 1:
            print("Usage: read <filename>")
            return True
        content = client.read_file(args[0])
        print(content)
        print(f"[{args[0]} served from {client.last_read_source}]")
    elif command == "write":
        match = WRITE_PATTERN.match(line)
        if not match:
            print('Usage: write <filename> "<content>"')
            return True
        content = match.group(2).replace("\\n", "\n")
        client.write_file(match.group(1), content)
        print("File written successfully.")
    elif command == "delete":
        if len(args) != 1:
            print("Usage: delete <filename>")
            return True
        client.delete_file(args[0])
        print("File deleted successfully.")
    elif command == "search":
        if len(args) != 1:
            print("Usage: search <keyword>")
            return True
        _print_search(client.search(args[0]))
    elif command == "ls":
        owner = args[0] if args else None
        files = client.list_files(owner)
        _print_listing(files, owner or client.username)
    elif command == "clear-cache":
        client.clear_cache()
        print("Cache cleared.")
    elif command == "integrity":
        _print_integrity(client.integrity())
    elif command == "status":
        _print_status(client.status())
    elif command == "config":
        _print_config(client.config())
    elif command == "init":
        proxy.init_system()
        print("System initialized.")
    elif command == "cleanup":
        proxy.cleanup_system()
        print("System cleaned up. Configuration preserved.")
    elif command == "help":
        print(HELP_TEXT)
    elif command == "exit":
        print("Goodbye.")
        return False
    else:
        print(f"Unknown command: {command}. Type 'help' for usage.")
    return True


def run(stream=None):
    """Read commands line by line until exit or end of input."""
    stream = stream or sys.stdin
    proxy = Proxy()
    client = Client(proxy)
    try:
        for raw in stream:
            line = raw.strip()
            if not line:
                continue
            try:
                if not handle_line(line, proxy, client):
                    break
            except DFSError as exc:
                print(exc.message)
            except OSError as exc:
                print(f"Error: {exc}")
    finally:
        client.disconnect()
    return 0


if __name__ == "__main__":
    sys.exit(run())
