"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import ProxyError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in (default users: user1/password123, user2/password234, user3/password345)
  logout                             Log out of the current session
  create <filename> <permission>     Create a file; permission: full | writable | readonly | private
  read <filename>                    Read a file (local cache first)
  write <filename> "<content>"       Overwrite a file with text content
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List a user's files and their replica distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica consistency of all files
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Initialize the system directory structure
  cleanup                            Delete user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


def _need(args, count, usage):
    if len(args) < count:
        raise ProxyError(f"Usage: {usage}")


def print_integrity(report):
    if not report:
        print("No files to check.")
        return
    for item in report:
        states = ", ".join(f"{s}={v}" for s, v in item["states"].items())
        line = f"{item['file']}: status={item['status']} consistent={'yes' if item['consistent'] else 'no'} replicas[{states}]"
        if item["repaired"]:
            line += f" repaired={','.join(item['repaired'])}"
        print(line)
    consistent = sum(1 for item in report if item["consistent"])
    print(f"Integrity check complete: {len(report)} file(s), {consistent} consistent.")


def print_status(status):
    clients = status["clients"]
    print(f"Active clients ({len(clients)}/{status['max_clients']}):")
    if not clients:
        print("  (none)")
    else:
        print(f"  {'CLIENT':<22}{'USER':<12}{'LOGIN TIME':<22}SESSION")
        for client in clients:
            print(f"  {client['client_id']:<22}{client['username']:<12}"
                  f"{client['login_time']:<22}{client['id']}")
    print("Storage servers:")
    for name, state in status["servers"].items():
        print(f"  {name:<12}{state}")
    print("File distribution:")
    for name, count in status["distribution"].items():
        print(f"  {name:<12}{count} replica(s)")
    print(f"Total files: {status['file_count']}")


def print_config(config):
    servers = config["storage_servers"]
    print("System configuration:")
    print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
    print(f"  Maximum clients: {config['max_clients']}")
    print(f"  Cache capacity limit: {config['cache_size']} files")
    print(f"  Operation timeout: {config['operation_timeout']} seconds")
    print(f"  Maximum file size: {config['max_file_size'] // 1024} KB")


def print_listing(rows, owner):
    if not rows:
        print(f"No readable files of {owner}.")
        return
    print(f"Files of {owner}:")
    for row in rows:
        dist = ", ".join(f"{s}={v}" for s, v in row["replicas"].items())
        print(f"  {row['name']:<20} perm={row['permission']:<9} size={row['size']:<7} "
              f"created={row['created']}  replicas: {dist}")


def print_search(result):
    cached = result["cache"]
    storage = result["storage"]
    print("Local cache matches:")
    if not cached:
        print("  (none)")
    for name in cached:
        print(f"  {name}")
    print("Storage matches:")
    if not storage:
        print("  (none)")
    for item in storage:
        locations = ", ".join(item["locations"]) or "none"
        print(f"  {item['identifier']} (owner={item['owner']}, permission={item['permission']}, "
              f"locations={locations})")


def execute(line, proxy, client):
    """Run one command line. Returns False when the program should exit."""
    try:
        tokens = shlex.split(line)
    except ValueError as exc:
        print(f"Error: {exc}")
        return True
    if not tokens:
        return True
    cmd = tokens[0].lower()
    args = tokens[1:]
    try:
        if cmd == "login":
            _need(args, 2, "login <username> <password>")
            print(client.login(args[0], args[1]))
        elif cmd == "logout":
            print(client.logout())
        elif cmd == "create":
            _need(args, 2, "create <filename> <permission>")
            print(client.create_file(args[0], args[1]))
        elif cmd == "read":
            _need(args, 1, "read <filename>")
            content = client.read_file(args[0])
            print(content)
            print(f"[{args[0]} | served from {client.last_read_source} | "
                  f"cache hit rate {client.cache_hit_rate:.0f}%]")
        elif cmd == "write":
            _need(args, 2, 'write <filename> "<content>"')
            print(client.write_file(args[0], " ".join(args[1:])))
        elif cmd == "delete":
            _need(args, 1, "delete <filename>")
            print(client.delete_file(args[0]))
        elif cmd == "search":
            _need(args, 1, "search <keyword>")
            print_search(client.search(args[0]))
        elif cmd == "ls":
            target = args[0] if args else None
            rows = client.list_files(target)
            print_listing(rows, target or client.username)
        elif cmd == "clear-cache":
            client.clear_cache()
            print("Cache cleared.")
        elif cmd == "integrity":
            print_integrity(client.integrity())
        elif cmd == "status":
            print_status(client.status())
        elif cmd == "config":
            print_config(client.config())
        elif cmd == "init":
            print(proxy.init_system())
        elif cmd == "cleanup":
            client.clear_cache()
            print(proxy.cleanup_system())
        elif cmd == "help":
            print(HELP_TEXT)
        elif cmd in ("exit", "quit"):
            return False
        else:
            print(f"Unknown command: {cmd}. Type 'help' for the command list.")
    except ProxyError as exc:
        print(str(exc))
    except OSError as exc:
        print(f"System error: {exc}")
    return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    print("Simplified Distributed File System. Type 'help' for commands.")
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if line == "":
                break
            if not execute(line.strip(), proxy, client):
                break
    except KeyboardInterrupt:
        print()
    finally:
        client.shutdown()
    print("Goodbye.")


if __name__ == "__main__":
    main()
