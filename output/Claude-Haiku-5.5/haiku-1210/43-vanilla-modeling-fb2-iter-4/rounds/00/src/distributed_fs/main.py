"""Command-line entry point. Run as: python src/distributed_fs/main.py"""
import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls
  clear-cache
  status
  integrity
  config
  init
  cleanup
  help
  exit"""


def _require_login(client):
    if not client.session_id:
        raise PermissionError("Please login first.")


def _print_status(status):
    print(f"Active Sessions: {status['active_count']} / {status['max_clients']}")
    if status["active_users"]:
        print("Active Users: " + ", ".join(status["active_users"]))
    print("Storage Servers:")
    for server, state in sorted(status["servers"].items()):
        print(f"  {server}: {state}")
    print("File Distribution:")
    for server, count in sorted(status["distribution"].items()):
        print(f"  {server}: {count} replica(s)")
    print(f"Total files: {status['file_count']}")


def _print_integrity(results):
    if not results:
        print("No files to check.")
        return
    for item in results:
        states = ", ".join(f"{s}={st}" for s, st in sorted(item["states"].items()))
        print(f"{item['identifier']}: {states} -> {item['result']}")
    print(f"Checked {len(results)} file(s).")


def _run(proxy, client, cmd, args):
    """Execute one command. Returns False when the program should exit."""
    if cmd == "exit":
        print("Exiting.")
        return False
    if cmd == "help":
        print(HELP_TEXT)
    elif cmd == "login":
        if len(args) != 2:
            print("Usage: login <username> <password>")
        elif client.session_id:
            print(f"Already logged in as {client.username}. Use logout first.")
        else:
            client.login(args[0], args[1])
            print("Login successful.")
    elif cmd == "logout":
        _require_login(client)
        print(client.logout())
    elif cmd == "create":
        if len(args) not in (1, 2):
            print("Usage: create <filename> <permission>")
            return True
        _require_login(client)
        permission = args[1] if len(args) == 2 else "private"
        print(client.create_file(args[0], permission))
    elif cmd == "read":
        if len(args) != 1:
            print("Usage: read <filename>")
            return True
        _require_login(client)
        content = client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)
    elif cmd == "write":
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return True
        _require_login(client)
        print(client.write_file(args[0], " ".join(args[1:])))
    elif cmd == "delete":
        if len(args) != 1:
            print("Usage: delete <filename>")
            return True
        _require_login(client)
        print(client.delete_file(args[0]))
    elif cmd == "search":
        if len(args) != 1:
            print("Usage: search <keyword>")
            return True
        _require_login(client)
        result = client.search(args[0])
        print("Cache matches: " + (", ".join(result["cache"]) or "none"))
        if not result["storage"]:
            print("Storage matches: none")
        else:
            print("Storage matches:")
            for item in result["storage"]:
                print(f"  {item['file_name']} (owner: {item['owner_id']}, "
                      f"permission: {item['permission']}) locations: {', '.join(item['locations'])}")
    elif cmd == "ls":
        _require_login(client)
        rows = client.list_files()
        if not rows:
            print("No files found.")
        for row in rows:
            replicas = " ".join(f"{s}={st}" for s, st in sorted(row["replicas"].items()))
            print(f"{row['file_name']}  owner={row['owner_id']}  permission={row['permission']}  "
                  f"size={row['size']}  {replicas}  cached={'yes' if row['cached'] else 'no'}")
    elif cmd == "clear-cache":
        print(client.clear_cache())
    elif cmd == "status":
        _print_status(proxy.status())
    elif cmd == "integrity":
        _print_integrity(proxy.integrity_check())
    elif cmd == "config":
        cfg = proxy.get_config()
        print(f"Storage servers: {cfg['storage_server_count']} ({', '.join(cfg['storage_servers'])})")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout threshold: {cfg['operation_timeout_threshold']} seconds")
    elif cmd == "init":
        print(proxy.init_system())
    elif cmd == "cleanup":
        print(proxy.cleanup_system())
    else:
        print(f"Unknown command: {cmd}. Type 'help' for a list of commands.")
    return True


def execute(proxy, client, line):
    """Parse and execute one input line. Returns False when the program should exit."""
    try:
        tokens = shlex.split(line)
    except ValueError:
        print("Error: unmatched quotation mark in command.")
        return True
    if not tokens:
        return True
    cmd, args = tokens[0].lower(), tokens[1:]
    try:
        return _run(proxy, client, cmd, args)
    except Exception as exc:
        print(exc)
        return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    print("Distributed file system ready. Type 'help' for commands.")
    try:
        while True:
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not execute(proxy, client, line):
                break
    finally:
        if client.session_id:
            try:
                client.logout()
            except Exception:
                pass
        client.cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
