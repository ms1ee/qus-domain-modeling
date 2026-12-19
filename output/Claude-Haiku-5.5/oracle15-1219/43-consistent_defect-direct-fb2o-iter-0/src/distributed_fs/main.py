"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
Commands are read line by line from stdin until "exit" or end of input.
"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402
from distributed_fs.settings import FSError  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>          Log in
  logout                               Log out
  create <filename> <permission>       Create file (writable | readonly | private | shared)
  read <filename>                      Read file
  write <filename> "<content>"         Write file
  delete <filename>                    Delete file
  search <keyword>                     Search local cache and storage servers
  ls [username]                        List files of a user and their distribution
  clear-cache                          Clear local cache
  integrity                            Check and repair replica consistency
  status                               Show sessions, storage servers and distribution
  config                               Show system configuration
  init                                 Initialize system directories
  cleanup                              Delete user data (config is kept)
  help                                 Show this help
  exit                                 Exit the system"""

USAGE = {
    "login": "Usage: login <username> <password>",
    "create": "Usage: create <filename> <permission>",
    "read": "Usage: read <filename>",
    "write": 'Usage: write <filename> "<content>"',
    "delete": "Usage: delete <filename>",
    "search": "Usage: search <keyword>",
}


def print_status(proxy):
    status = proxy.system_status()
    print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
    print("Storage servers:")
    for server, state in status["servers"].items():
        print(f"  {server}: {state}")
    print("File distribution:")
    if not status["files"]:
        print("  (no files)")
    for ident, locations in status["files"].items():
        print(f"  {ident}: {', '.join(locations) if locations else 'NONE'}")


def print_config(proxy):
    cfg = proxy.system_config
    servers = cfg["storage_servers"]
    print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
    print(f"Maximum clients: {cfg['max_clients']}")
    print(f"Cache capacity: {cfg['cache_size']} files")
    print(f"Operation timeout: {cfg['operation_timeout']} seconds")


def print_integrity(results):
    if not results:
        print("No files to check.")
        return
    for item in results:
        replicas = ", ".join(f"{s}={v}" for s, v in item["replicas"].items()) or "-"
        line = f"{item['identifier']}: {item['state']} [{replicas}]"
        if item["repaired"]:
            line += f" repaired={','.join(item['repaired'])}"
        print(line)
    print("Integrity check completed.")


def print_ls(rows, owner):
    if not rows:
        print(f"No files found for {owner}.")
        return
    print(f"Files of {owner}:")
    for row in rows:
        replicas = ", ".join(f"{s}={v}" for s, v in row["replicas"].items())
        print(
            f"  {row['name']} | permission={row['permission']} | size={row['size']} "
            f"| replicas: {replicas}"
        )


def print_search(result):
    print("Local cache matches:")
    if not result["cache"]:
        print("  (none)")
    for name in result["cache"]:
        print(f"  {name}")
    print("Storage server matches:")
    if not result["servers"]:
        print("  (none)")
    for item in result["servers"]:
        locations = ",".join(item["locations"]) or "NONE"
        print(
            f"  {item['identifier']} owner={item['owner']} "
            f"permission={item['permission']} locations={locations}"
        )


def handle_line(line, client, proxy):
    """Execute one command. Returns False when the shell should exit."""
    try:
        tokens = shlex.split(line)
    except ValueError:
        print("Invalid command syntax.")
        return True
    if not tokens:
        return True
    cmd = tokens[0].lower()
    args = tokens[1:]

    if cmd in USAGE and cmd not in ("write",):
        expected = {"login": 2, "create": 2, "read": 1, "delete": 1, "search": 1}[cmd]
        if len(args) != expected:
            print(USAGE[cmd])
            return True

    if cmd == "login":
        client.login(args[0], args[1])
        print("Login successful.")
    elif cmd == "logout":
        client.logout()
        print("Logout successful.")
    elif cmd == "create":
        client.create_file(args[0], args[1])
        print("File created successfully.")
    elif cmd == "read":
        content = client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)
    elif cmd == "write":
        if len(args) < 2:
            print(USAGE["write"])
            return True
        client.write_file(args[0], " ".join(args[1:]))
        print("File written successfully.")
    elif cmd == "delete":
        client.delete_file(args[0])
        print("File deleted successfully.")
    elif cmd == "search":
        print_search(client.search(args[0]))
    elif cmd == "ls":
        owner = args[0] if args else None
        rows = client.list_files(owner)
        print_ls(rows, owner or client.username)
    elif cmd == "clear-cache":
        client.clear_cache()
        print("Cache cleared.")
    elif cmd == "status":
        print_status(proxy)
    elif cmd == "config":
        print_config(proxy)
    elif cmd == "integrity":
        print_integrity(proxy.integrity_check())
    elif cmd == "init":
        proxy.init_system()
        print("System initialized.")
    elif cmd == "cleanup":
        proxy.cleanup()
        print("System cleaned up.")
    elif cmd == "help":
        print(HELP_TEXT)
    elif cmd == "exit":
        return False
    else:
        print(f"Unknown command: {cmd}. Type 'help' for the command list.")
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
            try:
                if not handle_line(line, client, proxy):
                    break
            except FSError as error:
                print(error.message)
            except OSError as error:
                print(f"System error: {error}")
            sys.stdout.flush()
    finally:
        client.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
