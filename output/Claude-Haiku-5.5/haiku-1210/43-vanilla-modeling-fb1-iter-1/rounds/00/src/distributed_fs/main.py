"""Command-line entry point.

Run as a script:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.dirname(_HERE)
# Avoid shadowing standard modules with this package's own module names
# when running as a script, and make the 'distributed_fs' package importable.
sys.path = [p for p in sys.path if os.path.abspath(p or os.curdir) != _HERE]
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Available commands:
  login <username> <password>        Log in to the system
  logout                             Log out and clean up local resources
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search files by name
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica integrity
  status                             Show system status
  config                             Show system configuration
  init                               Initialize the directory structure
  cleanup                            Delete user data (keeps config)
  help                               Show this help
  exit                               Exit the system"""

_ESCAPES = {"n": "\n", "t": "\t"}


def _unescape(text):
    return re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), m.group(1)), text)


def _parse_write_args(rest):
    """Parse '<filename> "<content>"'. Returns (filename, content) or (None, None)."""
    match = re.match(r"^(\S+)\s+(.*)$", rest, re.S)
    if not match:
        return None, None
    file_name, raw = match.group(1), match.group(2).strip()
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        raw = raw[1:-1]
    return file_name, _unescape(raw)


def _cmd_status(proxy):
    status = proxy.system_status()
    print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
    for session in status["sessions"]:
        print(f"  user={session['username']} client={session['client_id']} "
              f"status={session['login_status']} login_time={session['login_time']}")
    print("Storage servers:")
    for server_id, health in status["servers"].items():
        print(f"  {server_id}: {health}")
    print("File distribution:")
    if not status["files"]:
        print("  (no files)")
    for item in status["files"]:
        locations = ", ".join(item["locations"]) or "none"
        print(f"  {item['file_id']} -> {locations}")


def _cmd_integrity(proxy):
    results = proxy.integrity_check()
    if not results:
        print("No files to check.")
    for item in results:
        replicas = ", ".join(f"{s}={st}" for s, st in item["replicas"].items())
        print(f"{item['file_id']}: {item['status']} | {replicas}")
    print("Integrity check complete.")


def _cmd_config(proxy):
    cfg = proxy.get_config()
    print("System configuration:")
    print(f"  Storage server count: {cfg['storage_server_count']}")
    print(f"  Maximum clients: {cfg['max_clients']}")
    print(f"  Cache capacity limit: {cfg['cache_size']}")
    print(f"  Operation timeout (seconds): {cfg['operation_timeout']}")
    print(f"  Maximum file size (bytes): {cfg['max_file_size']}")


def _cmd_search(client, keyword):
    result = client.search(keyword)
    print("Local cache: " + (", ".join(result["cache"]) or "none"))
    if not result["servers"]:
        print("No files found on storage servers.")
    for item in result["servers"]:
        locations = ", ".join(item["locations"]) or "none"
        print(f"{item['file_name']}  owner={item['owner']}  locations={locations}")


def _cmd_ls(client, owner):
    entries = client.list_files(owner)
    if not entries:
        print("No files found.")
        return
    for entry in entries:
        distribution = ", ".join(f"{s}={st}" for s, st in entry["distribution"].items())
        print(f"{entry['file_name']}  owner={entry['owner']}  size={entry['size']}  "
              f"permission={entry['permission']}  distribution: {distribution}")


def handle_command(line, proxy, client):
    """Execute one command line. Returns False when the program should exit."""
    parts = line.split(None, 1)
    command = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    args = rest.split()

    if command == "login":
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return True
        client.login(args[0], args[1])
        print("Login successful.")
    elif command == "logout":
        if not client.session_id:
            print("Not logged in.")
        else:
            client.logout()
            print("Logout successful.")
    elif command == "create":
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return True
        client.create_file(args[0], args[1])
        print("File created successfully.")
    elif command == "read":
        if len(args) != 1:
            print("Usage: read <filename>")
            return True
        content = client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)
    elif command == "write":
        file_name, content = _parse_write_args(rest)
        if file_name is None:
            print('Usage: write <filename> "<content>"')
            return True
        client.write_file(file_name, content)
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
        _cmd_search(client, args[0])
    elif command == "ls":
        if len(args) > 1:
            print("Usage: ls [username]")
            return True
        _cmd_ls(client, args[0] if args else None)
    elif command == "clear-cache":
        client.clear_cache()
        print("Cache cleared.")
    elif command == "integrity":
        _cmd_integrity(proxy)
    elif command == "status":
        _cmd_status(proxy)
    elif command == "config":
        _cmd_config(proxy)
    elif command == "init":
        proxy.init_system()
        print("System initialized.")
    elif command == "cleanup":
        proxy.cleanup_system()
        print("Cleanup completed. Configuration preserved.")
    elif command == "help":
        print(HELP_TEXT)
    elif command == "exit":
        print("Exiting system.")
        return False
    else:
        print(f"Unknown command: {command}. Type 'help' for available commands.")
    return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                sys.stdout.write("> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            try:
                if not handle_command(line, proxy, client):
                    break
            except FSError as exc:
                print(exc.message)
            except Exception as exc:  # keep the shell alive on unexpected errors
                print(f"Error: {exc}")
    finally:
        if client.session_id:
            try:
                client.logout()
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
