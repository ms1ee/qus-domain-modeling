"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
Each running process acts as one client. Commands are read from stdin.
"""
import os
import re
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>          log in as a user
  logout                               log out
  create <filename> <permission>       permission: full | writable | readonly | private
  read <filename>                      read a file (cache first)
  write <filename> "<content>"         write a file
  delete <filename>                    delete a file
  search <keyword>                     search local cache and storage servers
  ls [username]                        list files of a user with replica status
  clear-cache                          clear the local cache
  integrity                            check and repair replica integrity
  status                               show clients, storage servers and file distribution
  config                               show system configuration
  init                                 initialize directory structure
  cleanup                              delete user data (keeps config/)
  help                                 show this help
  exit                                 exit the program"""

WRITE_PATTERN = re.compile(r"^write\s+(\S+)\s+(.*)$", re.DOTALL)
ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


def unescape(text):
    return re.sub(
        r"\\(.)",
        lambda m: ESCAPES.get(m.group(1), "\\" + m.group(1)),
        text,
        flags=re.DOTALL,
    )


def parse_write(line):
    """Return (file_name, content) or None if the command is malformed."""
    match = WRITE_PATTERN.match(line.strip())
    if not match:
        return None
    file_name = match.group(1)
    rest = match.group(2).strip()
    if not rest:
        return None
    if len(rest) >= 2 and rest[0] == '"' and rest[-1] == '"':
        return file_name, unescape(rest[1:-1])
    return file_name, rest


def print_listing(label, items):
    if not items:
        print(f"No files found for {label}.")
        return
    print(f"Files of {label}:")
    for item in items:
        replicas = ", ".join(f"{s}={st}" for s, st in sorted(item["distribution"].items()))
        print(f"  {item['file_name']}  permission={item['permission']}  "
              f"size={item['size']}B  replicas: {replicas}")


def print_search(result):
    print("Local cache matches:")
    if result["cache"]:
        for name in result["cache"]:
            print(f"  {name}")
    else:
        print("  (none)")
    print("Storage server matches:")
    if result["storage"]:
        for item in result["storage"]:
            print(f"  {item['file_name']}  owner={item['owner']}  "
                  f"permission={item['permission']}  servers={','.join(item['servers']) or '-'}")
    else:
        print("  (none)")


def print_integrity(report):
    if not report:
        print("No files to check.")
        return
    for entry in report:
        replicas = ", ".join(f"{s}={st}" for s, st in sorted(entry["replicas"].items()))
        print(f"{entry['file_name']} (owner={entry['owner']}): {entry['status']} | replicas: {replicas}")


def print_status(status):
    print(f"Active clients (max {status['max_clients']}):")
    if not status["clients"]:
        print("  (none)")
    for client in status["clients"]:
        print(f"  {client['clientId']}  user={client['username']}  "
              f"status={client['loginStatus']}  pid={client['pid']}")
    print("Storage servers:")
    for server, state in sorted(status["servers"].items()):
        print(f"  {server}: {state}")
    print("File distribution:")
    if not status["files"]:
        print("  (none)")
    for file_id, servers in status["files"].items():
        print(f"  {file_id}: {', '.join(servers) if servers else '-'}")


def print_config(config):
    print(f"Storage server count: {config['storage_server_count']}")
    print(f"Maximum clients: {config['max_clients']}")
    print(f"Cache capacity limit: {config['cache_size']} files")
    print(f"Operation timeout: {config['operation_timeout']} seconds")
    print(f"Maximum file size: {config['max_file_size']} bytes")


def handle_line(line, client, proxy):
    """Execute one command. Returns False when the program should exit."""
    stripped = line.strip()
    parts = stripped.split()
    if not parts:
        return True
    command = parts[0].lower()
    args = parts[1:]

    if command == "login":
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
        parsed = parse_write(stripped)
        if parsed is None:
            print('Usage: write <filename> "<content>"')
        else:
            print(client.write_file(parsed[0], parsed[1]))
    elif command == "delete":
        if len(args) != 1:
            print("Usage: delete <filename>")
        else:
            print(client.delete_file(args[0]))
    elif command == "search":
        if len(args) != 1:
            print("Usage: search <keyword>")
        else:
            print_search(client.search(args[0]))
    elif command == "ls":
        if len(args) > 1:
            print("Usage: ls [username]")
        else:
            owner = args[0] if args else None
            print_listing(owner or "current user", client.list_files(owner))
    elif command == "clear-cache":
        print(client.clear_cache())
    elif command == "integrity":
        print_integrity(proxy.integrity_check())
    elif command == "status":
        print_status(proxy.system_status())
    elif command == "config":
        print_config(proxy.get_config())
    elif command == "init":
        print(proxy.init_system())
    elif command == "cleanup":
        print(proxy.cleanup_system())
    elif command == "help":
        print(HELP_TEXT)
    elif command == "exit":
        print(client.close())
        return False
    else:
        print(f"Unknown command: {parts[0]}. Type 'help' for available commands.")
    return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    interactive = sys.stdin.isatty()
    if interactive:
        print("Distributed file system ready. Type 'help' for commands.")
    try:
        while True:
            if interactive:
                print("> ", end="", flush=True)
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            try:
                keep_running = handle_line(line, client, proxy)
            except FSError as exc:
                print(exc)
                keep_running = True
            except Exception as exc:  # keep the shell alive on unexpected errors
                print(f"Error: {exc}")
                keep_running = True
            sys.stdout.flush()
            if not keep_running:
                break
    except KeyboardInterrupt:
        pass
    finally:
        client.close()


if __name__ == "__main__":
    main()
